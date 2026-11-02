# ADR-0026 — Document management v2: case documents, verification records and sensitivity

**Status:** **Accepted** for PR2-M4 (project owner, PR2-M4 decision package, 2026-11-02),
with the storage clarification below. Proposed at PR2-M0 (2026-10-26); the proposed text
is kept unchanged.
**Deciders:** PR2 project team; approver.
**Relates to:** ADR-0012 (S3 only), ADR-0014, ADR-0019, ADR-0023.

## Context

PR1 evidence is application-scoped (`application_documents`, bucket `sl-dlrbvp-documents`),
with immutable content metadata, SHA-256 and ETag, per-type `version_no`, retained removal
lifecycle and freeze after submission; survey photos and certificate PDFs have their own
tables and buckets. PR2 needs documents for any case or entity (rights, groups, disputes,
notices, payments, legacy records), verification status, sensitivity and access rules
(prompt §29–§30).

## Proposed decision

1. **`documents`** (new): id, type (configurable `document_types`), version and
   `supersedes_document_id`, object key, SHA-256, size, content type, uploader, uploaded at,
   sensitivity (`PUBLIC_NOTICE`, `INTERNAL`, `PERSONAL`, `RESTRICTED`), status. Content
   metadata immutable; never deleted.
2. **`document_links`**: document ↔ case / parcel / right / group / dispute / person, with
   link role. Access is derived from the linked resource's authorization plus the
   sensitivity rule (`document:view_sensitive` for PERSONAL/RESTRICTED).
3. **`document_verifications`**: append-only rows (PENDING, VERIFIED, REJECTED, EXPIRED,
   REPLACED; verifier, date, reason, notes). Current status = latest row. Annotations are
   separate rows, never written into the object.
4. **PR1 tables stay**. `application_documents` and `survey_photos` are exposed through the
   v2 read model by a view/adapter; new uploads for applications keep using the PR1 table
   so PR1 behaviour and tests are unchanged. Decision on later consolidation is out of PR2.
5. **Storage**: S3 API only (ADR-0012), existing buckets plus `sl-dlrbvp-case-documents`
   and `sl-dlrbvp-legacy-scans`; presigned downloads as in PR1; upload validation reused
   (`services/upload_validation.py`).
6. VERIFIED means "checked by a prototype officer". It never implies external authenticity
   (prompt §30).

## Consequences

- Duplicate document hash becomes a risk indicator (PR2-M8).
- Required-document workflow guards read the latest verification status.

## Acceptance clarifications (PR2-M4 decision package, 2026-11-02)

- **Storage (narrows item 5):** case documents reuse the existing DOCUMENTS bucket under
  the key prefix `case_documents/` (ADR-0023 A-14). The new buckets
  `sl-dlrbvp-case-documents` and `sl-dlrbvp-legacy-scans` are **not** created; the locked
  three-bucket configuration of ADR-0012 is unchanged, as for field evidence (ADR-0022
  L-7). Legacy scans are a PR2-M9 matter and need their own decision.
- Implemented in increment M4-E; nothing is built before it.
- VERIFIED still means "checked by a prototype officer"; external authenticity and legal
  sufficiency of any document: **LEGAL VALIDATION REQUIRED**.
