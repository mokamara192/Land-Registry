#!/usr/bin/env bash
# Package, install, approve and commit the landregistry chaincode as a
# chaincode-as-a-service definition (ADR-0015). Idempotent and non-destructive.
#
#   - fresh channel:                commits CC_VERSION at sequence 1;
#   - committed version differs:    upgrades to CC_VERSION at committed sequence + 1
#                                   (ledger state is kept; nothing is reset);
#   - committed version matches:    changes nothing;
#   - an org already approved this exact definition (same sequence, version and
#     package ID): its approve step is skipped.
# The committed definition (version and sequence) is printed at the end.
#
# The package contains only connection details (the code runs in the
# fabric-chaincode container), so its bytes - and therefore its package ID -
# are deterministic: tar entries use a fixed mtime and owner, gzip omits names.
source "$(dirname "$0")/env.sh"

WORK="${ARTIFACTS}/chaincode"
mkdir -p "$WORK/pkg"
cp "${CONFIG_DIR}/chaincode/connection.json" "$WORK/pkg/connection.json"
printf '{"type":"ccaas","label":"%s"}' "$CC_LABEL" > "$WORK/pkg/metadata.json"

TAR_OPTS=(--sort=name --mtime='2026-01-01 00:00:00Z' --owner=0 --group=0 --numeric-owner)
( cd "$WORK/pkg" && tar "${TAR_OPTS[@]}" -cf - connection.json | gzip -n > code.tar.gz )
( cd "$WORK/pkg" && tar "${TAR_OPTS[@]}" -cf - metadata.json code.tar.gz | gzip -n > "../${CC_LABEL}.tar.gz" )
PACKAGE="${WORK}/${CC_LABEL}.tar.gz"

PACKAGE_ID="$(peer lifecycle chaincode calculatepackageid "$PACKAGE")"
log "package id ${PACKAGE_ID}"
# The chaincode container reads its ID from here (it waits for the file).
printf '%s' "$PACKAGE_ID" > "${ARTIFACTS}/${CC_NAME}.packageid"
chmod a+r "${ARTIFACTS}/${CC_NAME}.packageid"

for org in nla dla; do
  use_org "$org"
  if peer lifecycle chaincode queryinstalled 2>/dev/null | grep -q "Package ID: ${PACKAGE_ID},"; then
    log "already installed on peer0.${org}"
  else
    log "installing on peer0.${org}"
    peer lifecycle chaincode install "$PACKAGE"
  fi
done

query_committed() {
  peer lifecycle chaincode querycommitted --channelID "$CHANNEL_NAME" --name "$CC_NAME" 2>/dev/null || true
}
committed_field() {
  # $1 = committed text, $2 = Version | Sequence
  printf '%s' "$1" | sed -n "s/.*$2: \([^,]*\),.*/\1/p"
}
print_committed() {
  use_org nla
  local out
  out="$(query_committed)"
  printf '%s\n' "$out"
  log "committed definition: ${CC_NAME} version $(committed_field "$out" Version) sequence $(committed_field "$out" Sequence)"
}

use_org nla
COMMITTED="$(query_committed)"
COMMITTED_SEQ="$(printf '%s' "$COMMITTED" | sed -n 's/.*Sequence: \([0-9]*\),.*/\1/p')"
COMMITTED_VER="$(printf '%s' "$COMMITTED" | sed -n 's/.*Version: \([^,]*\),.*/\1/p')"

if [ -n "$COMMITTED_SEQ" ] && [ "$COMMITTED_VER" = "$CC_VERSION" ]; then
  log "definition ${CC_NAME} ${CC_VERSION} already committed at sequence ${COMMITTED_SEQ}"
  print_committed
  exit 0
fi
SEQUENCE=$(( ${COMMITTED_SEQ:-0} + 1 ))
if [ -n "$COMMITTED_SEQ" ]; then
  log "upgrading ${CC_NAME} from ${COMMITTED_VER} (seq ${COMMITTED_SEQ}) to ${CC_VERSION} (seq ${SEQUENCE})"
fi

for org in nla dla; do
  use_org "$org"
  # Idempotent approve: a re-run after a partial deploy (approved, not yet
  # committed) must not re-approve the same definition.
  APPROVED="$(peer lifecycle chaincode queryapproved --channelID "$CHANNEL_NAME" --name "$CC_NAME" \
    --sequence "$SEQUENCE" 2>/dev/null || true)"
  if grep -qF "version: ${CC_VERSION}," <<<"$APPROVED" \
     && grep -qF "package-id: ${PACKAGE_ID}," <<<"$APPROVED"; then
    log "${CORE_PEER_LOCALMSPID} already approved ${CC_NAME} ${CC_VERSION} seq ${SEQUENCE}"
    continue
  fi
  log "approving ${CC_NAME} ${CC_VERSION} seq ${SEQUENCE} for ${CORE_PEER_LOCALMSPID}"
  peer lifecycle chaincode approveformyorg -o "$ORDERER_ADDRESS" \
    --ordererTLSHostnameOverride "$ORDERER_HOST" --tls --cafile "$ORDERER_CA" \
    --channelID "$CHANNEL_NAME" --name "$CC_NAME" --version "$CC_VERSION" \
    --package-id "$PACKAGE_ID" --sequence "$SEQUENCE" --signature-policy "$CC_POLICY"
done

use_org nla
peer lifecycle chaincode checkcommitreadiness --channelID "$CHANNEL_NAME" --name "$CC_NAME" \
  --version "$CC_VERSION" --sequence "$SEQUENCE" --signature-policy "$CC_POLICY" --output json

log "committing ${CC_NAME} ${CC_VERSION} seq ${SEQUENCE}"
peer lifecycle chaincode commit -o "$ORDERER_ADDRESS" --ordererTLSHostnameOverride "$ORDERER_HOST" \
  --tls --cafile "$ORDERER_CA" --channelID "$CHANNEL_NAME" --name "$CC_NAME" \
  --version "$CC_VERSION" --sequence "$SEQUENCE" --signature-policy "$CC_POLICY" \
  --peerAddresses peer0.nla.sl-dlrbvp.local:7051 --tlsRootCertFiles "$(peer_tls_ca nla)" \
  --peerAddresses peer0.dla.sl-dlrbvp.local:7051 --tlsRootCertFiles "$(peer_tls_ca dla)"

log "chaincode definition committed"
print_committed
