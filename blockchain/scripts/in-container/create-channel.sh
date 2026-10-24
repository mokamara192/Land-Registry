#!/usr/bin/env bash
# Create landchannel on the orderer (channel participation API) and join both
# peers. Idempotent: an existing channel or membership is detected and kept.
source "$(dirname "$0")/env.sh"

retry() {
  local attempts="$1"; shift
  local n=1
  until "$@"; do
    if [ "$n" -ge "$attempts" ]; then return 1; fi
    n=$((n + 1)); sleep 3
  done
}

if osnadmin channel list -o "$ORDERER_ADMIN_ADDRESS" --ca-file "$ORDERER_CA" \
     --client-cert "$ORDERER_ADMIN_TLS_CERT" --client-key "$ORDERER_ADMIN_TLS_KEY" 2>/dev/null \
     | grep -q "\"name\": \"${CHANNEL_NAME}\""; then
  log "orderer already serves ${CHANNEL_NAME}"
else
  log "joining orderer to ${CHANNEL_NAME}"
  retry 10 osnadmin channel join --channelID "$CHANNEL_NAME" \
    --config-block "${ARTIFACTS}/${CHANNEL_NAME}.block" \
    -o "$ORDERER_ADMIN_ADDRESS" --ca-file "$ORDERER_CA" \
    --client-cert "$ORDERER_ADMIN_TLS_CERT" --client-key "$ORDERER_ADMIN_TLS_KEY"
fi

for org in nla dla; do
  use_org "$org"
  if peer channel list 2>/dev/null | grep -qx "$CHANNEL_NAME"; then
    log "peer0.${org} already joined ${CHANNEL_NAME}"
  else
    log "joining peer0.${org} to ${CHANNEL_NAME}"
    retry 10 peer channel join -b "${ARTIFACTS}/${CHANNEL_NAME}.block"
  fi
done
log "channel ready"
