#!/bin/sh
# Start the chaincode server once the deploy step has published the package ID.
# The ID is written by blockchain/scripts/in-container/deploy-chaincode.sh into
# the shared (read-only here) Fabric artifacts volume.
set -eu
ID_FILE="${CHAINCODE_ID_FILE:-/fabric/channel-artifacts/landregistry.packageid}"
waited=0
while [ ! -s "$ID_FILE" ]; do
  if [ "$waited" -eq 0 ]; then
    echo "waiting for chaincode package id at ${ID_FILE} (run: fabric_network.py deploy)"
  fi
  waited=$((waited + 1))
  sleep 2
done
CHAINCODE_ID="$(cat "$ID_FILE")"
export CHAINCODE_ID
echo "starting landregistry chaincode server ${CHAINCODE_ID} on ${CHAINCODE_SERVER_ADDRESS}"
exec ./node_modules/.bin/fabric-chaincode-node server \
  --chaincode-address="$CHAINCODE_SERVER_ADDRESS" --chaincode-id="$CHAINCODE_ID" \
  --module-path=/cc
