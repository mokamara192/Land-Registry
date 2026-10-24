#!/usr/bin/env bash
# Read-only inspection of the development network. Never changes state.
source "$(dirname "$0")/env.sh"
set +e

echo "== orderer channels"
osnadmin channel list -o "$ORDERER_ADMIN_ADDRESS" --ca-file "$ORDERER_CA" \
  --client-cert "$ORDERER_ADMIN_TLS_CERT" --client-key "$ORDERER_ADMIN_TLS_KEY"

for org in nla dla; do
  use_org "$org"
  echo "== peer0.${org}: channels"
  peer channel list
  echo "== peer0.${org}: ${CHANNEL_NAME} height"
  peer channel getinfo -c "$CHANNEL_NAME"
  echo "== peer0.${org}: installed chaincode"
  peer lifecycle chaincode queryinstalled
done

use_org nla
echo "== committed definition"
peer lifecycle chaincode querycommitted --channelID "$CHANNEL_NAME" --name "$CC_NAME"
echo "== contract info (evaluate)"
peer chaincode query -C "$CHANNEL_NAME" -n "$CC_NAME" -c '{"function":"GetContractInfo","Args":[]}'
exit 0
