#!/usr/bin/env bash
# Shared settings for the SL-DLRBVP development Fabric network scripts.
# Runs inside the hyperledger/fabric-tools container (ADR-0015).
# PROTOTYPE ONLY: synthetic organisations, development identities.
set -euo pipefail

export FABRIC_ROOT=/fabric
export ORGS="${FABRIC_ROOT}/organizations"
export ARTIFACTS="${FABRIC_ROOT}/channel-artifacts"
export CONFIG_DIR=/config

export CHANNEL_NAME="${FABRIC_CHANNEL:-landchannel}"
export CC_NAME="${FABRIC_CHAINCODE:-landregistry}"
export CC_VERSION="${FABRIC_CHAINCODE_VERSION:-1.1.0}"
export CC_LABEL="${CC_NAME}_${CC_VERSION}"
# Both organisations must endorse every chaincode transaction (ADR-0003).
export CC_POLICY="AND('NLAMSP.peer','DLAMSP.peer')"

export ORDERER_HOST=orderer.sl-dlrbvp.local
export ORDERER_ADDRESS="${ORDERER_HOST}:7050"
export ORDERER_ADMIN_ADDRESS="${ORDERER_HOST}:7053"
export ORDERER_DIR="${ORGS}/ordererOrganizations/sl-dlrbvp.local"
export ORDERER_CA="${ORDERER_DIR}/tlsca/tlsca.sl-dlrbvp.local-cert.pem"
export ORDERER_ADMIN_TLS_CERT="${ORDERER_DIR}/orderers/${ORDERER_HOST}/tls/server.crt"
export ORDERER_ADMIN_TLS_KEY="${ORDERER_DIR}/orderers/${ORDERER_HOST}/tls/server.key"

log() { printf '[fabric %s] %s\n' "$(date -u +%H:%M:%S)" "$*"; }

# Point the peer CLI at one organisation's peer, using that org's ADMIN
# identity. Admin identities stay inside the tools container; the backend uses
# only the User1 client identity through the adapter.
use_org() {
  local org="$1"
  local domain="${org}.sl-dlrbvp.local"
  local msp
  case "$org" in
    nla) msp=NLAMSP ;;
    dla) msp=DLAMSP ;;
    *) echo "unknown org: $org" >&2; return 1 ;;
  esac
  export CORE_PEER_TLS_ENABLED=true
  export CORE_PEER_LOCALMSPID="$msp"
  export CORE_PEER_ADDRESS="peer0.${domain}:7051"
  export CORE_PEER_TLS_ROOTCERT_FILE="${ORGS}/peerOrganizations/${domain}/peers/peer0.${domain}/tls/ca.crt"
  export CORE_PEER_MSPCONFIGPATH="${ORGS}/peerOrganizations/${domain}/users/Admin@${domain}/msp"
}

peer_tls_ca() {
  local domain="$1.sl-dlrbvp.local"
  echo "${ORGS}/peerOrganizations/${domain}/peers/peer0.${domain}/tls/ca.crt"
}
