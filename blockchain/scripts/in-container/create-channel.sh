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

# Join once; a peer that already holds the channel ledger is treated as joined.
# (PR1-M10: after a peer restart the membership check below could run before the
# peer accepted connections, and the join then failed on the existing ledger.)
join_peer() {
  local out
  if out="$(peer channel join -b "${ARTIFACTS}/${CHANNEL_NAME}.block" 2>&1)"; then
    printf '%s\n' "$out"
    return 0
  fi
  if printf '%s' "$out" | grep -q "ledger \[${CHANNEL_NAME}\] already exists with state \[ACTIVE\]"; then
    log "peer0.${org} already holds the ${CHANNEL_NAME} ledger"
    return 0
  fi
  printf '%s\n' "$out" >&2
  return 1
}

for org in nla dla; do
  use_org "$org"
  # A refused connection is not "not joined": wait until the peer answers first.
  if ! retry 20 peer channel list >/dev/null 2>&1; then
    log "peer0.${org} is not answering; cannot decide channel membership"
    exit 1
  fi
  if peer channel list 2>/dev/null | grep -qx "$CHANNEL_NAME"; then
    log "peer0.${org} already joined ${CHANNEL_NAME}"
  else
    log "joining peer0.${org} to ${CHANNEL_NAME}"
    retry 10 join_peer
  fi
done
log "channel ready"
