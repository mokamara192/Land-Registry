# SL-DLRBVP — Non-functional acceptance

Phase 1, version 1.0, 2026-09-22. Parent: [SRS](software-requirements-specification.md). Status: mandatory quality requirements with proposed measurement profiles. No stakeholder has approved numeric service commitments, device fleet, budget or operating hours. **Proposed targets are not approved SLAs.**

## Measurement profiles and unresolved targets

Owners must record approval/change, evidence, environment and date in D-06/D-08/D-14/D-16/D-18 before release commitments. These bounded proposals make future measurements repeatable; they do not establish production capacity.

| Target | Proposed value / profile | Decision owner and gate |
| --- | --- | --- |
| T-01 Dataset/load | 10,000 parcels; median 40 vertices, maximum 1,000; 50 concurrent users including 10 surveyors; representative history/holds and 100 certificate-verification samples | Product/GIS/operations; before performance architecture acceptance |
| T-02 Server latency | p95 ordinary reads and exact-reference verification ≤2 s; bounded spatial search/overlap ≤5 s; document/async operations measured separately | Product/engineering; before Phase 2 capacity design exit |
| T-03 Load procedure | 10-minute warm-up then 60-minute measurement, realistic authenticated mix documented in test data; record hardware, cache state, throughput, p50/p95/p99 and errors; no unbounded viewport | QA/operations; before implementation benchmark acceptance |
| T-04 Field connectivity | 72-hour data-retention/offline endurance exercise, app restart and permission-expiry cases; reconnect at 1 Mbps uplink, 300 ms round-trip with scripted outages and a separately recorded packet-loss profile | Field/security leads; before Phase 9 acceptance; offline unlock duration remains a separate approved policy |
| T-05 Online revocation | Sensitive writes check current authority at commit; propose ≤60 s propagation for protected reads. If current authority cannot be established, sensitive writes fail closed | Security/IAM lead; before Phase 6 acceptance |
| T-06 File limits | Initial test envelope: 10 MiB per uploaded document and 20 required-document slots per application; separately enumerate photos/plans and total survey attachment sizes before approval | Registry/field/security leads; before upload/mobile design; large real survey plans may require revised limits |
| T-07 Availability | Candidate ≥99.5% monthly availability for pilot core access and public verification, measured separately over 30 days; approved maintenance treatment must be explicit | Sponsor/operations; before deployment architecture commitment |
| T-08 Recovery | Candidate service RPO ≤1 hour and RTO ≤8 hours for the recoverable consistent registry set, including required object versions and signing/trust material; funding/custody must support these values | Sponsor/operations/security; before Phase 2 recovery architecture exit |
| T-09 Usability | Candidate ≥90% unaided completion of defined routine tasks after standard onboarding, with at least five representative participants per pilot role; report errors and assistance, not population-wide statistical claims | Product/field lead; before pilot readiness |
| T-10 Devices/support | Android device/OS/RAM/storage fleet, accessible browsers, service/support hours, languages, operational response times and offline authorization interval are not yet selected | Product/ICT/field/security leads; before dependent feature acceptance |

The 72-hour exercise tests evidence survival and reconnection. It does not authorize 72-hour access on an expired credential. Locked data must survive until lawful recovery. No local-storage requirement promises recovery from complete physical device loss before synchronization; the field operating procedure must manage that residual risk.

## Quality requirements

| ID | Requirement | Pass condition / evidence | Owner |
| --- | --- | --- | --- |
| NF-01 Performance | Bound ordinary and spatial operations and keep expensive work observable/asynchronous | AC-34 meets approved T-01–T-03; include refused overload and error rates; partial/empty unauthorized results cannot be used to fake speed | Engineering/QA |
| NF-02 Integrity | Preserve atomic affected-right changes, immutable lineage, stable identities and idempotency under concurrent commands/failure | AC-05, AC-12, AC-13, AC-17, AC-36: zero unauthorized/duplicate official transitions or partial rights changes in the acceptance suite | Backend/QA |
| NF-03 Authentication/security | Enforce current scoped authority, MFA, safe recovery, encryption in transit/at rest, key/secret protection, input/output protections and bounded abuse controls | AC-01–AC-03, AC-24–AC-26, AC-29; approved T-05 and credential policy; no unresolved critical/high exploitable issue in pilot scope; document threat/penetration review evidence | Security/IAM |
| NF-04 Privacy | Enforce minimization, purpose/field/row controls, no confidential ledger content and governed retention | AC-03, AC-20, AC-23, AC-27, AC-31, AC-32 show no forbidden disclosure across tested channels; approved LV-07 before live data | Privacy/security |
| NF-05 Spatial accuracy | Preserve source reference systems, accepted survey provenance and approved measurement/topology rules | AC-11/AC-12 against approved control points and expected classifications; numeric tolerances supplied under LV-03 rather than invented from display precision | GIS/survey lead |
| NF-06 Offline resilience | Retain every acknowledged local save through process restart, interrupted sync and expiry; provide visible recovery/conflict state | AC-07–AC-10, AC-29 under T-04 and approved T-10; zero silent loss or duplicate accepted logical submission within tested failure modes | Mobile/QA |
| NF-07 Availability/degradation | Distinguish usable, read-only, queued and unavailable capabilities; never report unverified evidence as valid | AC-19, AC-26, AC-32/33; approved T-07 measured by synthetic journeys and incident records, independently for core and verification | Operations |
| NF-08 Recovery | Protect and restore mutually consistent data, objects, evidence, configurations and keys | AC-35 meets approved T-08; restore into isolation, reconcile pending/confirmed proofs and demonstrate missing-object/key detection; test before pilot and after material changes | Operations/security |
| NF-09 Accessibility | Target web WCAG 2.2 AA and accessible native tasks, keyboard/screen-reader support, meaningful focus/errors and no color-only status | AC-34 automated checks plus manual assistive-technology review of all core tasks; no critical task inaccessible in the approved device/browser profile | Product/QA |
| NF-10 Observability/audit | Correlate operations and detect stale proofs, sync failure, integrity incidents and recovery gaps while minimizing telemetry | AC-24, AC-26; every tested critical event is attributable; alerts have an owner/runbook and tested routing; no secrets or private payloads in public probes | Operations/security |
| NF-11 Maintainability | Preserve typed contracts, modular domains, reproducible dependencies, migrations and documentation with meaningful regression tests | Reviewed phase evidence and CP suite; lock/build manifests and dependency support/license checks when code exists; package upgrades assess native compatibility | Engineering |
| NF-12 Interoperability | Provide versioned REST/OpenAPI, explicit geometry exchange conventions, compatible object storage and adapter boundaries | Contract/authorization tests, coordinate round trips and unsupported-version handling; external unavailability follows approved fallback; no dummy response claims legal clearance | API/integration lead |
| NF-13 File safety | Quarantine untrusted files, enforce quotas and complete-object linkage, prevent active-content execution and verify critical released bytes | AC-30/AC-31 under approved T-06; scanner failure cannot release evidence; adversarial uploads and direct-object access fail safely | Security/documents lead |
| NF-14 Ledger reliability | Persist approved commitments durably, confirm validated matching commits, reconcile timeouts and preserve privacy | AC-32/AC-33 show one logical accepted proof and explicit pending/rejected states; no fixed commit-latency guarantee without measured topology | Fabric/backend lead |
| NF-15 Capacity/resource use | Bound pagination, queries, map packs, upload queues and reports; preserve meaningful backpressure | AC-07, AC-20, AC-27, AC-34 demonstrate limits at approved T-01/T-06/T-10; exhaustion cannot corrupt evidence or bypass authorization | Engineering/operations |
| NF-16 Usability/operations | Plain-language progress, saved drafts, clear corrections and assisted service; trained staff with support/runbooks | AC-04, AC-23, AC-34/35 under approved T-09/T-10; onboarding, escalation and incident/recovery rehearsal recorded | Product/operations |

WCAG 2.2 AA is the existing Phase 0 accessibility target, not a claim of completed compliance. Formal reference: [W3C WCAG 2.2](https://www.w3.org/TR/WCAG22/).

## Measurement definitions

Latency is server ingress to complete response under the declared profile; end-to-end user timing is recorded separately with network/device conditions. Report successful requests and failures together, not percentiles filtered to a conveniently fast subset. Spatial tests include polygon complexity, dataset distribution and accepted-history size. Upload durations separate transport, scanning and finalization.

Availability is successful completion of the defined synthetic journey divided by scheduled observations, corroborated by incident duration. Public verification success requires a truthful usable result; returning HTTP success with an incorrect VALID result is a correctness failure, not uptime. Approved planned-maintenance accounting is recorded before measurement, not retroactively removed.

RPO is the maximum permitted loss of acknowledged server-side work relative to the failure time. The consistent recoverable point is limited by the oldest necessary database/object/key/receipt component, not the newest database backup alone. RTO runs from declared service loss to restored, reconciled service demonstrated by required journeys. Field-only unsynced evidence is tracked separately.

Operational security configuration (session lifetimes, algorithms, rate limits, device-integrity policy, MFA recovery, proof freshness and alert thresholds) must have an owner and tested rationale in Phase 2/6/20. Earlier draft numbers are not automatically approved policy.

## Legacy NFR reconciliation

Legacy `.kiro` NFR identifiers remain historical references; current `NF-` IDs are deliberately distinct to avoid silently changing their meaning.

| Legacy family / members | Current mapping | Disposition |
| --- | --- | --- |
| NFR-1.1–NFR-1.10 | NF-01, NF-06, NF-13, NF-14, NF-15 | Replace conflicting unapproved 500-user/national-query/latency assumptions with measured pilot profile; job/provider-dependent targets remain to be agreed |
| NFR-2.1–NFR-2.6 | NF-11, NF-15 | Preserve growth requirement; pod counts, replicas, MinIO nodes and topology belong to architecture, not a mandatory pilot minimum |
| NFR-3.1–NFR-3.6 | NF-07, NF-08, NF-10 | Reconcile availability and recovery scope; targets explicitly proposed; ledger outage cannot imply unrestricted completion/publication |
| NFR-4.1–NFR-4.14 | NF-03, NF-10, NF-13 | Preserve security outcomes; algorithms, TTLs, vendors, mobile pinning/root response and rate limits require threat/device analysis |
| NFR-5.1–NFR-5.7 | NF-04 | Preserve minimization and private off-chain data; validate purposes, disclosure, retention and hosting |
| NFR-6.1–NFR-6.8 | NF-06, NF-09, NF-16 | Retain accessibility/saved work and use Phase 0 WCAG 2.2 AA target; acknowledge only durable saves rather than promising arbitrary timer-based persistence |
| NFR-7.1–NFR-7.5 | NF-12 | Preserve versioned contracts/adapters; no mandatory WatermelonDB protocol or fictitious live adapter result |
| NFR-8.1–NFR-8.5 | NF-04, NF-10 | Preserve append-only attributable evidence; partition layout is later design and audit fields require minimization |
| NFR-9.1–NFR-9.6 | NF-02, NF-08, NF-13, NF-14 | Restore a consistent set and preserve integrity; ordering topology and backup technology await architecture |
| NFR-10.1–NFR-10.5 | NF-11 | Preserve conventions, reproducibility, documentation and ADRs; meaningful risk tests take precedence over arbitrary coverage percentages |

## Approval record

All targets T-01–T-10: **PROPOSED / NOT APPROVED**. Owners have not yet provided measurement evidence or signed commitments. A document checker can verify completeness and traceability only. Architecture may explore alternatives using these assumptions, but dependent live release cannot pass without approved values and test evidence.
