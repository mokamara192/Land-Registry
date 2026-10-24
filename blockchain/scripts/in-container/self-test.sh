#!/usr/bin/env bash
# Network self-test using the real peers (no backend involved):
#   1. the contract answers a read-only query on both peers;
#   2. an anchor submitted by a DLA identity is REFUSED by the chaincode
#      (only the NLA application identity may anchor), and nothing is written.
# Uses a synthetic, clearly fake anchor that never reaches the backend.
source "$(dirname "$0")/env.sh"
set +e
FAIL=0
pass() { echo "  PASS  $*"; }
fail() { echo "  FAIL  $*"; FAIL=1; }

for org in nla dla; do
  use_org "$org"
  if peer chaincode query -C "$CHANNEL_NAME" -n "$CC_NAME" \
       -c '{"function":"GetContractInfo","Args":[]}' | grep -q '"contract":"landregistry"'; then
    pass "GetContractInfo answers on peer0.${org}"
  else
    fail "GetContractInfo on peer0.${org}"
  fi
done

ANCHOR_ID="reg:v1:00000000-0000-4000-8000-0000000000aa"
HASH="$(printf 'self-test' | sha256sum | cut -c1-64)"
ARG=$(printf '{"anchorSchema":"sl-dlrbvp/registration-anchor/v1","anchorId":"%s","eventType":"INITIAL_REGISTRATION","parcelId":"00000000-0000-4000-8000-0000000000aa","parcelRef":"SL-WAU-000000","registrationRef":"00000000-0000-4000-8000-0000000000aa","ownershipStateRef":"osr:v1:00000000-0000-4000-8000-0000000000aa","payloadHash":"%s","geometryHash":"%s","ownershipStateHash":"%s","registeredAt":"2026-01-01T00:00:00.000000Z"}' \
  "$ANCHOR_ID" "$HASH" "$HASH" "$HASH")
ESCAPED=$(printf '%s' "$ARG" | sed 's/"/\\"/g')

use_org dla
# The DLA *Admin* is still not the NLA application identity, so it must fail.
OUT=$(peer chaincode invoke -o "$ORDERER_ADDRESS" --ordererTLSHostnameOverride "$ORDERER_HOST" \
  --tls --cafile "$ORDERER_CA" -C "$CHANNEL_NAME" -n "$CC_NAME" \
  --peerAddresses peer0.nla.sl-dlrbvp.local:7051 --tlsRootCertFiles "$(peer_tls_ca nla)" \
  --peerAddresses peer0.dla.sl-dlrbvp.local:7051 --tlsRootCertFiles "$(peer_tls_ca dla)" \
  -c "{\"function\":\"AnchorRegistration\",\"Args\":[\"${ESCAPED}\"]}" --waitForEvent 2>&1)
if printf '%s' "$OUT" | grep -q 'SL_ACCESS_DENIED'; then
  pass "AnchorRegistration by a DLA identity is refused (SL_ACCESS_DENIED)"
else
  fail "AnchorRegistration by a DLA identity was not refused: $(printf '%s' "$OUT" | tail -n 2)"
fi

use_org nla
FOUND=$(peer chaincode query -C "$CHANNEL_NAME" -n "$CC_NAME" \
  -c "{\"function\":\"GetRegistrationAnchor\",\"Args\":[\"${ANCHOR_ID}\"]}" 2>&1)
if printf '%s' "$FOUND" | grep -q '"found":false'; then
  pass "the refused anchor was not written"
else
  fail "unexpected anchor state: ${FOUND}"
fi

if [ "$FAIL" -eq 0 ]; then echo "SELF-TEST PASSED"; else echo "SELF-TEST FAILED"; fi
exit "$FAIL"
