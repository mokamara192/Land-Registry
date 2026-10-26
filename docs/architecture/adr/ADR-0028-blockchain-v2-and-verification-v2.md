# ADR-0028 — Blockchain v2 canonical events, verification v2 and authorized external verification

**Status:** Proposed (PR2-M0, 2026-10-26). Decision due before PR2-M10 implementation
(external verification clients: PR2-M9).
**Deciders:** PR2 project team; approver.
**Relates to:** ADR-0003, ADR-0005, ADR-0007, ADR-0010, ADR-0015, ADR-0016, ADR-0017,
ADR-0021, ADR-0022, ADR-0024.

> **PROTOTYPE.** PostgreSQL/PostGIS is the authoritative operational registry; Fabric is
> the integrity and audit verification layer. Fabric never determines legal validity. The
> evidential effect of a ledger record: **LEGAL VALIDATION REQUIRED**.

## Verified baseline (2026-10-26)

`landregistry` chaincode **1.2.0, sequence 3**, approvals NLAMSP and DLAMSP, on
`landchannel`; Fabric peer/orderer **2.5.16**; both peers at height 404; supported event
types INITIAL_REGISTRATION, CERTIFICATE_ISSUED, CERTIFICATE_REVOKED, OWNERSHIP_TRANSFER;
schemas `sl-dlrbvp/registration-anchor/v1`, `certificate-anchor/v1`, `transfer-anchor/v1`;
installed packages 1.0.0, 1.1.0, 1.2.0. Ledger scan: 70 registrations MATCH, 46
certificates (18 MATCH, 12 REVOKED, 16 SUPERSEDED), 16 transfers MATCH.

## Proposed decision

1. **Keep every PR1 function, key prefix (`reg:v1:`, `cert:v1:`, `xfer:v1:`, `osr:v1:`),
   schema and anchor table unchanged.** PR1 anchors must verify identically after the
   upgrade (AC2-30).
2. **Map prompt events to PR1 where they already exist**: PARCEL_REGISTERED and the initial
   RIGHT_REGISTERED are covered by INITIAL_REGISTRATION; OWNERSHIP_TRANSFERRED by
   OWNERSHIP_TRANSFER; CERTIFICATE_ISSUED/REVOKED unchanged.
3. **New events, hash-only**: RIGHT_REGISTERED (non-initial), RIGHT_ENDED,
   RESTRICTION_REGISTERED, RESTRICTION_RELEASED, BOUNDARY_VERSIONED,
   DISPUTE_RESOLUTION_ANCHORED. One generic chaincode function family
   (`AnchorRegistryEvent`, `GetRegistryEvent`, `VerifyRegistryEvent`,
   `GetParcelEventChain`) with per-type schemas `sl-dlrbvp/<type>-anchor/v1` and key
   `evt:v1:<event_type>:<id>`; payloads carry ids, references and SHA-256 digests only,
   never names, shares, document content or reason text.
4. **One generic off-chain table `ledger_events`** for the new types, with the same
   delivery state machine, lease, reconciliation and unknown-outcome handling as PR1
   anchors; `blockchain_transactions` gains a nullable FK (exactly-one-subject CHECK
   extended).
5. **Upgrade path**: chaincode 1.3.0 **sequence 4**, adapter 0.4.0, via the existing
   non-destructive `fabric_network.py upgrade` with both organisations approving; ledger
   volumes kept. The decision to anchor each new type is taken per type at PR2-M10 ("where
   justified").
6. **Verification v2**: public page shows verification status, certificate status,
   issuance date, parcel-safe reference, issuing prototype authority, superseded/revoked
   status, integrity status, verification timestamp and blockchain reference where
   appropriate; statuses VALID / INVALID / REVOKED / SUPERSEDED / UNAVAILABLE;
   UNAVAILABLE ≠ INVALID; owner masked (ADR-0010).
7. **Authorized external verification** (no new role): one Keycloak confidential
   service-account client per synthetic institution (client-credentials grant, client
   scope `external-verify`), mapped to `integration_clients` listing permitted facts
   (certificate validity, registration state, restriction existence, integrity match).
   Responses add only those facts to the public projection; rate-limited and audited per
   client. Needs an ADR-0005 amendment note (new grant type) on acceptance.

## Consequences

- Chaincode tests (`test/*.test.ts`) and the real-network scenario runner gain v2 cases;
  outage/restart scenarios must pass for the new types.
- A failed upgrade must leave 1.2.0 seq 3 serving; rollback plan documented in M10.
