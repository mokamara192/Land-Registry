# PR1-RC1 build manifest

Release candidate identifier: **PR1-RC1** (Prototype Release 1, release candidate 1).
No production semantic version is defined; component image tags below are prototype
build tags. PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE SYSTEM.

Code baseline: the PR1-M10 baseline commit on `main`, recorded in
`PR1-M10-COMPLETION.md` once approved (starting point: M9 baseline
`9d36830dbecbf10e9edbc6350ed4cf55c1809b72`, record
`d798bf411fb0711c3a951babcb457845b71fafe3`). API, web, mobile, chaincode and adapter are
all built from that single commit (monorepo). No secrets appear here.

```json
{
  "release": "PR1-RC1",
  "codeBaseline": "PR1-M10 baseline commit on main (see PR1-M10-COMPLETION.md)",
  "database": {
    "migrationHead": "0012_m9_ownership_transfers",
    "postgresql": "16.9",
    "postgis": "3.5.2",
    "image": "postgis/postgis:16-3.5@sha256:94146ac37bc61e2322f88016056c5920729cb8c64c8542ed590af8fc2abdac07",
    "storageSrid": 4326,
    "measurementSrid": 32628
  },
  "api": {
    "image": "sl-dlrbvp/api:0.1.0 (local build)",
    "base": "python:3.13-slim@sha256:70729b46c69b4f1e97c4822c1af3df53a1476cf5ddc6c087c0c10bc3a5678c2f",
    "python": "3.13.16",
    "fastapi": "0.142.4",
    "sqlalchemy": "2.1.4",
    "weasyprint": "70.0"
  },
  "web": {
    "package": "@sl-dlrbvp/web 0.1.0",
    "image": "sl-dlrbvp/web:0.1.0 (local build)",
    "base": "node:24-slim@sha256:a5f4366e834695d5f363b920c104953a535d3a9864d1bdf74566a0ebe01daee5",
    "node": "24.22.0",
    "next": "16.4.1",
    "react": "19.2.3"
  },
  "mobile": {
    "package": "@sl-dlrbvp/mobile (shared React Native app, Android + iOS)",
    "reactNative": "0.87.1",
    "nativeBuild": "none produced (ANDROID NATIVE FIELD VALIDATION PENDING, IOS DEVICE VALIDATION PENDING)"
  },
  "fabric": {
    "peerOrdererTools": "2.5.16 (digest-pinned)",
    "couchdb": "3.4.2",
    "channel": "landchannel",
    "chaincode": { "name": "landregistry", "version": "1.2.0", "sequence": 3,
                   "packageId": "landregistry_1.2.0:ab22a53fd94dc1a7a3d595bd4cacc8cf138731db30c2921b59c7c1063a202e33",
                   "approvals": ["NLAMSP", "DLAMSP"],
                   "image": "sl-dlrbvp/landregistry-chaincode:1.2.0",
                   "fabricContractApi": "2.5.8" },
    "gatewayAdapter": { "version": "0.3.1", "image": "sl-dlrbvp/fabric-gateway-adapter:0.3.1",
                        "fabricGateway": "@hyperledger/fabric-gateway 1.13.0",
                        "grpcJs": "1.14.6",
                        "node": "22.23.4" }
  },
  "identity": { "keycloak": "26.8.0", "realm": "sl-dlrbvp" },
  "objectStorage": { "seaweedfs": "4.48", "access": "S3 API only" },
  "schemaVersions": {
    "registrationAnchor": "sl-dlrbvp/registration-anchor/v1",
    "certificateAnchor": "sl-dlrbvp/certificate-anchor/v1",
    "transferAnchor": "sl-dlrbvp/transfer-anchor/v1",
    "certificateTemplates": ["pr1-certificate-v1", "pr1-certificate-v2"],
    "certificateSnapshot": "v1 (initial registration), v2 (transfer replacement)"
  },
  "tooling": { "dockerEngine": "29.9.2", "compose": "5.6.0", "pnpm": "12.10.1",
               "hostNode": "24.22.0", "hostPython": "3.15.0 (health and release scripts)" }
}
```

Canonical payload versions follow `docs/blockchain/CANONICAL-PAYLOAD.md`,
`docs/prototype/CERTIFICATE-SPECIFICATION.md` and
`docs/blockchain/TRANSFER-CANONICAL-PAYLOAD.md` (each `v1`, with `hash_version` per
ADR-0007). PR1-M10 changes none of them.
