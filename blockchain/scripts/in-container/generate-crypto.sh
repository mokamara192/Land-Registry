#!/usr/bin/env bash
# Generate DEVELOPMENT crypto material and the landchannel genesis block.
# Idempotent: existing material is kept, so a running ledger is never
# invalidated by accident. Only `fabric_network.py reset` removes it.
source "$(dirname "$0")/env.sh"

mkdir -p "$ORGS" "$ARTIFACTS"

if [ -d "${ORGS}/peerOrganizations/nla.sl-dlrbvp.local" ]; then
  log "crypto material already present; keeping it"
else
  log "generating development identities with cryptogen"
  cryptogen generate --config="${CONFIG_DIR}/crypto-config.yaml" --output="$ORGS"
fi

if [ -f "${ARTIFACTS}/${CHANNEL_NAME}.block" ]; then
  log "genesis block for ${CHANNEL_NAME} already present; keeping it"
else
  log "creating genesis block for ${CHANNEL_NAME}"
  FABRIC_CFG_PATH="$CONFIG_DIR" configtxgen \
    -profile LandChannel \
    -outputBlock "${ARTIFACTS}/${CHANNEL_NAME}.block" \
    -channelID "$CHANNEL_NAME"
fi

# Peers and orderer run as non-root inside their images; keys must be readable.
chmod -R a+rX "$FABRIC_ROOT"
log "crypto ready"
