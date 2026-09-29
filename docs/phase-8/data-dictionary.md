# Phase 8 data dictionary

2026-09-27. Additive catalogue under [ADR-029–ADR-031](../adr/phase-8-decisions.md). The frozen Phase 3 SQL/catalogue and applied migrations 0001–0008 are preserved. [registration-tables.sql](../../apps/api/migrations/assets/registration-tables.sql) is the exact SQL reference; [schema-additions.json](schema-additions.json) records columns, DDL, indexes and applied asset digests.

## `workflow.registration_profiles`

Immutable deployment-controlled SYNTHETIC_ONLY policy settings. No runtime insert privilege; no profile is seeded by migrations. References explicit allowed tenure/model/right sets, CRS and transformations, accuracy, evidence freshness, notice duration, topology and recording/effect rules. No null array members; analysis/search transformation references must differ.

| Column | SQL definition |
| --- | --- |
| `policy_version_id` | `policy_version_id uuid PRIMARY KEY REFERENCES workflow.policy_versions(id)` |
| `validation_status` | `validation_status text NOT NULL CHECK(validation_status='SYNTHETIC_ONLY')` |
| `tenure_type_ids` | `tenure_type_ids uuid[] NOT NULL CHECK(cardinality(tenure_type_ids) BETWEEN 1 AND 16)` |
| `interest_models` | `interest_models text[] NOT NULL CHECK(cardinality(interest_models)>0 AND interest_models <@ ARRAY['SOLE','FRACTIONAL','UNDIVIDED','COLLECTIVE'])` |
| `right_kinds` | `right_kinds text[] NOT NULL CHECK(cardinality(right_kinds)>0 AND right_kinds <@ ARRAY['OWNERSHIP','LEASE','OTHER_VALIDATED_RIGHT'])` |
| `native_srid` | `native_srid integer NOT NULL REFERENCES gis.crs_definitions(srid)` |
| `analysis_srid` | `analysis_srid integer NOT NULL REFERENCES gis.crs_definitions(srid)` |
| `analysis_transformation_id` | `analysis_transformation_id uuid NOT NULL REFERENCES gis.transformations(id)` |
| `search_transformation_id` | `search_transformation_id uuid NOT NULL REFERENCES gis.transformations(id)` |
| `maximum_accuracy_m` | `maximum_accuracy_m numeric NOT NULL CHECK(maximum_accuracy_m>0 AND maximum_accuracy_m<'Infinity'::numeric)` |
| `freshness_seconds` | `freshness_seconds integer NOT NULL CHECK(freshness_seconds BETWEEN 1 AND 86400)` |
| `notice_seconds` | `notice_seconds integer NOT NULL CHECK(notice_seconds BETWEEN 0 AND 31536000)` |
| `allow_holes` | `allow_holes boolean NOT NULL` |
| `allow_multipart` | `allow_multipart boolean NOT NULL` |
| `allow_touching` | `allow_touching boolean NOT NULL` |
| `effect_mode` | `effect_mode text NOT NULL CHECK(effect_mode IN ('RECORDED_PENDING','ON_RECORDING'))` |
| `required_external_checks` | `required_external_checks text[] NOT NULL CHECK(required_external_checks <@ ARRAY['IDENTITY','COURT','TAX','PAYMENT','ENCUMBRANCE','OTHER'])` |
| `created_at` | `created_at timestamptz NOT NULL DEFAULT clock_timestamp()` |

## `workflow.registration_cases`

Mutable coordination pointers for one application, its attributed applicant account and pinned parcel draft. Unique active case per parcel; all case links permanently prevent informal Phase 7 draft editing. Composite parcel/draft, case/submission and case/review foreign keys preserve parent ownership. Review-pointer FKs are deferred for atomic inserts.

| Column | SQL definition |
| --- | --- |
| `case_id` | `case_id uuid PRIMARY KEY REFERENCES workflow.applications(case_id)` |
| `parcel_id` | `parcel_id uuid NOT NULL REFERENCES registry.parcels(id)` |
| `applicant_user_id` | `applicant_user_id uuid NOT NULL REFERENCES iam.users(id)` |
| `intake_draft_id` | `intake_draft_id uuid NOT NULL` |
| `reviewer_id` | `reviewer_id uuid REFERENCES iam.users(id)` |
| `survey_id` | `survey_id uuid REFERENCES field.surveys(id)` |
| `survey_review_id` | `survey_review_id uuid` |
| `document_review_id` | `document_review_id uuid` |
| `approval_id` | `approval_id uuid REFERENCES workflow.decisions(id)` |
| `approved_submission_id` | `approved_submission_id uuid` |
| `notice_id` | `notice_id uuid REFERENCES workflow.public_notices(id)` |
| `suspended_state` | `suspended_state text` |
| `active` | `active boolean NOT NULL DEFAULT true` |
| `created_at` | `created_at timestamptz NOT NULL DEFAULT clock_timestamp()` |

## `workflow.registration_submissions`

Immutable closed rights proposal for exactly one application version. Includes holder party/version references and exact fractions within a bounded JSON object; detailed semantic checks run in the guarded function. A submitted snapshot is a new immutable version, never a timestamp update to a draft.

| Column | SQL definition |
| --- | --- |
| `application_version_id` | `application_version_id uuid PRIMARY KEY` |
| `case_id` | `case_id uuid NOT NULL REFERENCES workflow.registration_cases(case_id)` |
| `details` | `details jsonb NOT NULL CHECK(jsonb_typeof(details)='object' AND octet_length(details::text)<=14000)` |
| `created_at` | `created_at timestamptz NOT NULL DEFAULT clock_timestamp()` |

## `workflow.registration_reviews`

Immutable SURVEY or DOCUMENTS review bound to the exact case/submission, actor and evidence. Survey reviews require exact surveyVersionId and proposalId; document reviews forbid both. Canonical parent/version and current capability checks occur before creation and final use.

| Column | SQL definition |
| --- | --- |
| `id` | `id uuid PRIMARY KEY` |
| `case_id` | `case_id uuid NOT NULL REFERENCES workflow.registration_cases(case_id)` |
| `application_version_id` | `application_version_id uuid NOT NULL` |
| `kind` | `kind text NOT NULL CHECK(kind IN ('SURVEY','DOCUMENTS'))` |
| `actor_id` | `actor_id uuid NOT NULL REFERENCES iam.users(id)` |
| `manifest_id` | `manifest_id uuid NOT NULL REFERENCES evidence.manifests(id)` |
| `survey_version_id` | `survey_version_id uuid REFERENCES field.survey_versions(id)` |
| `proposal_id` | `proposal_id uuid REFERENCES gis.proposed_geometries(id)` |
| `created_at` | `created_at timestamptz NOT NULL DEFAULT clock_timestamp()` |

## `workflow.registration_objection_resolutions`

One immutable decision per objection, bound to case and submission. CLEARED or CORRECTION_REQUIRED; the original objection and decision evidence remain intact. Current unresolved objections block advancement, including objections received after approval.

| Column | SQL definition |
| --- | --- |
| `objection_id` | `objection_id uuid PRIMARY KEY REFERENCES workflow.objections(id)` |
| `case_id` | `case_id uuid NOT NULL REFERENCES workflow.registration_cases(case_id)` |
| `application_version_id` | `application_version_id uuid NOT NULL` |
| `decision_id` | `decision_id uuid NOT NULL REFERENCES workflow.decisions(id)` |
| `outcome` | `outcome text NOT NULL CHECK(outcome IN ('CLEARED','CORRECTION_REQUIRED'))` |
| `created_at` | `created_at timestamptz NOT NULL DEFAULT clock_timestamp()` |

## `workflow.registration_commands`

Immutable principal/operation receipt with exact action, case, JSON payload, evidence and original allowlisted result. Audit and canonical-event references commit atomically; changed requests or current authorization loss cannot reuse a receipt.

| Column | SQL definition |
| --- | --- |
| `principal_id` | `principal_id uuid NOT NULL REFERENCES iam.users(id)` |
| `operation_id` | `operation_id uuid NOT NULL` |
| `case_id` | `case_id uuid NOT NULL REFERENCES workflow.registration_cases(case_id)` |
| `action` | `action text NOT NULL` |
| `payload` | `payload jsonb NOT NULL CHECK(jsonb_typeof(payload)='object' AND octet_length(payload::text)<=16384)` |
| `manifest_id` | `manifest_id uuid NOT NULL REFERENCES evidence.manifests(id)` |
| `result` | `result jsonb NOT NULL CHECK(jsonb_typeof(result)='object')` |
| `audit_entry_id` | `audit_entry_id uuid NOT NULL REFERENCES ops.audit_entries(id)` |
| `event_id` | `event_id uuid NOT NULL REFERENCES ops.domain_events(id)` |
| `created_at` | `created_at timestamptz NOT NULL DEFAULT clock_timestamp()` |

## Existing entities and constraints

All six new tables enable and force RLS and revoke PUBLIC rights. The five immutable tables reject UPDATE, DELETE and TRUNCATE. The coordination root changes only through its narrow function owner. The runtime API/worker/session/audit roles cannot write these tables or assume that owner. No immutable collection guard is weakened.

| Existing addition | Contract |
| --- | --- |
| `workflow.objections.received_by` | uuid REFERENCES iam.users(id); nullable for historical rows |
| `workflow.objections.application_version_id` | uuid; composite FK (case_id,application_version_id) to application_versions(application_id,id) |
| `workflow.external_checks.application_version_id` | uuid; composite FK (case_id,application_version_id) to application_versions(application_id,id) |

New registration objections always populate receiver/submission. Required external checks must bind the exact current submission; a historical null reference cannot satisfy readiness. Canonical cases, applications, tasks, notices, decisions, survey versions, boundaries, rights, holders and effect events remain in their Phase 3 tables. No replacement legal entity is introduced.

Indexes:

- `CREATE UNIQUE INDEX ix_registration_active_parcel ON workflow.registration_cases(parcel_id) WHERE active;`
- `CREATE INDEX ix_registration_applicant ON workflow.registration_cases(applicant_user_id,case_id);`
- `CREATE INDEX ix_registration_case_scope ON workflow.cases(jurisdiction_id,state_code,id) WHERE kind='REGISTRATION';`
- `CREATE INDEX ix_registration_commands_case ON workflow.registration_commands(case_id,created_at);`

## Function boundary and migration impact

0009 creates the six tables, three additive columns, sealed role revision 3, internal guarded functions and the registration API execution grants. Only registration_mutate/get/version/history/search are executable by the API role. Internal helpers validate references, manifests, profiles, rights, canonical independence, survey/evidence completeness and atomic recording; all fix search_path and revoke PUBLIC execution. The role loses schema CREATE after deployment. Phase 7 link protection is extended through a reviewed replacement, leaving its frozen source untouched.

0010 replaces only the ambiguous task-column reference in the existing registration command function, asserting the expected original fragment. 0011 supplies schema USAGE for its already granted read-only proof-stream link check. Neither grants proof writes or runtime role membership. The schema head is `0011_registration_proof_read`; no downgrade deletes history.

Recording stores native professional geometry and derived WGS84 search geometry with transformation, measurement, decision and evidence provenance. It creates new right versions and sealed holder sets, appending recording/effect events and separately moving recorded/operative pointers according to the explicit synthetic profile. Existing official, legal, certificate and proof fields retain their meanings.

Real legal profiles, numbering, retrospective effective dates, verified object/signature ingestion and production activation require further reviewed forward migrations and institutional acceptance. LEGAL VALIDATION REQUIRED.
