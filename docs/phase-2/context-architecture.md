# Context architecture

Phase 2, version 1.0, 2026-09-22. [Package index](README.md). Sources: master sections 2/4/36–39, Phase 1 role model, IF-01–IF-11 and LV-01–LV-08. Related decisions: ADR-001, ADR-004, ADR-012.

## System purpose and authority

SL-DLRBVP manages evidence and authorized land-administration actions for a controlled pilot. It connects applications, surveys, rights/interests, restrictions, transfers, certificates and their audit/proof history. Technical validation checks consistency, access and integrity. Competent institutions and people retain legal decision-making authority.

The registry authority, data controller/custodian, district jurisdictions, survey authority and participating Fabric organizations are roles awaiting confirmation under D-01–D-05/D-12 and LV-01–LV-04. No named ministry or traditional representative is assigned statutory powers by this diagram.

```mermaid
flowchart LR
    public[Public user] -->|Approved exact-reference verification| registry[SL-DLRBVP]
    citizen[Citizen and landholder] -->|Applications and entitled records| registry
    surveyor[Surveyor and field officer] -->|Assigned evidence and later sync| registry
    officer[Land registration officer] -->|Review and mandated decisions| registry
    district[District land administrator] -->|Scoped assignment and oversight| registry
    national[National administrator] -->|Granted configuration and oversight| registry
    community[Customary and community authority] -->|Validated representation and consent| registry
    institution[Authorized financial institution] -.->|Purpose-limited requests| registry
    legal[Competent legal and survey authorities] -->|Rules and authoritative outcomes| registry
    registry <-->|Identity and assurance| iam[Keycloak]
    registry <-->|Approved commitments and receipts| ledger[Permissioned Fabric organizations]
    registry -->|Permitted map resources| maps[Licensed or self-hosted maps]
    registry -.->|Governed future adapters| external[Identity, court, tax and payment sources]
    registry -->|Approved minimal notifications| delivery[Enabled messaging providers]
    operators[Operators and independent auditors] -->|Separated operational access| registry
```

Dashed relationships are conditional/future self-service integration, not presumed live dependencies. Institutions and community representatives may participate through authorized assisted entry. An assisted operator, represented party, witness and approver remain separately attributed.

## Trust and information boundaries

| Boundary | What is trusted | What must be checked |
| --- | --- | --- |
| Internet/public client | Nothing asserted by the client | Approved disclosure, bounded lookup, no private object credentials or existence oracle |
| Authenticated browser/mobile | A validated current authentication context | Registry grant, assignment, relationship, purpose, state and independent approval; payload roles never grant authority |
| Disconnected field device | Evidence saved under a prior scoped offline policy | Signature/manifest, current authority on reconnect, base version, accuracy and conflicts before server acceptance |
| Legal/operational institutions | Only verified mandates and approved policy evidence | Jurisdiction, effective policy, actor capacity, supporting evidence and separation of duties |
| Storage/identity infrastructure | Contracted service behavior within its security boundary | Integrity, authorization, key custody, recovery and availability; cloud/provider location requires approval |
| Fabric participants | Endorsement/ordering and recorded commitment under agreed governance | Validated commit, matching event/version, membership/key state and privacy; endorsement is not legal judgment |
| External sources | Provenance of obtained evidence, not automatic clearance | Authenticity, scope, freshness, authorized manual fallback and outages |

All citizen names, identity evidence, family details, private photographs, signature material and case narratives remain in controlled off-chain stores. Even ledger metadata and exact boundaries can be sensitive. Public views are dedicated allowlisted projections, disabled for real data until LV-07 approval.

## Scope and operational failure policy

The pilot includes the eleven master MVP priorities plus evidence storage, restrictions/holds, referral, notifications, reporting and recovery needed to use them safely. Full mortgage servicing, detailed hearings, broad institution portals, mass migration and national expansion remain the Phase 1 backlog.

Missing mandatory consent, external clearance, legal policy or survey standards prevents dependent completion. A missing basemap need not stop raw field capture. A ledger outage leaves durable pending proof, and a current adverse certificate status takes precedence over a stale proof cache. Failure of email/push does not roll back a registered decision.

The engineering team owns architecture and implementation quality; the sponsor owns resources and pilot acceptance; competent reviewers own legal/policy validation; operators own service/key/recovery procedures. None of these responsibilities implies approval evidence has already been obtained.
