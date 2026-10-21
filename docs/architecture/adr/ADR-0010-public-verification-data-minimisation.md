# ADR-0010 — Public verification data minimisation and owner-name masking

**Status:** Accepted · **Date:** 2026-10-08 · **Milestone:** PR1-M0 (approver direction)
**Related:** ADR-0005 (authentication), ADR-0007 (certificates), SECURITY.md

## Context

Public certificate verification must be usable by anyone with a QR code, a certificate
number or a parcel ID, with no authentication. Its purpose is to answer one question:
*is this certificate genuine, current and unencumbered?*

Answering that does not require disclosing who the owner is. An unauthenticated,
rate-limited endpoint that returns full owner names over a national parcel set is a
bulk-disclosure surface, regardless of intent. PR1-M0 left this open pending direction;
the approver has now directed that owner names be masked by default on the public portal.

**LEGAL VALIDATION REQUIRED** on what a land registry in Sierra Leone may or must
disclose publicly. This ADR takes the privacy-preserving default; it does not assert what
the statutory disclosure rule is.

## Decision

### 1. Public verification returns a minimised projection

Prioritised fields, in this order:

| Field | Public | Note |
|---|---|---|
| Parcel ID (`parcel_code`) | Yes | Primary public reference |
| Certificate number | Yes | |
| Registration status | Yes | Parcel registration state |
| Certificate status | Yes | `VALID`, `INVALID`, `REVOKED`, `SUPERSEDED`, `SUSPENDED` |
| Parcel area | Yes | Authoritative server-computed `area_sqm` |
| General location | Yes | District, chiefdom, community only — no street address, no coordinates |
| Blockchain integrity status | Yes | Hash match + ledger anchor confirmation |
| Encumbrance / restriction status | Yes, as a flag | Presence and type only, never holder identity or amounts |
| Owner name | **Masked by default** | See §2 |
| Successor certificate number | Yes, when `SUPERSEDED` | Enables following the chain |
| Registration date, issuing authority | Yes | |

Never returned publicly: national ID references, contact details, street addresses,
precise parcel geometry or coordinates, documents, survey photos, officer notes, applicant
or transferee details, audit records, encumbrance holders.

### 2. Owner-name masking

Default public rendering masks each name token to its initial, preserving token structure:

```
Mohamed Osman Kamara   →  M****** O**** K*****
Mariama Bangura        →  M****** B******
Abu-Bakarr Sesay       →  A**-B***** S****
```

Rules:
1. Tokenise on whitespace; render tokens in original order.
2. Within a token, split on `-` and `'`, preserving those separators, and mask each
   sub-token independently.
3. For a sub-token of length *n*: keep character 1, replace the remaining *n−1* with `*`.
   A single-character sub-token renders as that character.
4. Masking operates on grapheme clusters, so accented characters are not corrupted.
5. Masking is applied **server-side** in the public response serialiser. The full name is
   never sent to the public client and then hidden in the UI.

Known tradeoff: length-preserving masking leaks name length. Accepted because it matches
the approved presentation and keeps the output recognisable to a legitimate holder
checking their own certificate. A `FIXED` mode (`M*** O*** K***`, uniform width) is
implemented behind the same configuration flag for deployments that want to remove the
length signal.

### 3. Configuration flag retained

`PUBLIC_OWNER_NAME_DISCLOSURE` with values:

| Value | Behaviour | PR1 |
|---|---|---|
| `MASKED` | Initial-plus-asterisks as above | **default** |
| `FIXED` | Uniform-width masking, no length signal | available |
| `HIDDEN` | Omit the field entirely | available |
| `FULL` | Disclose the full name | available, **not** used in PR1 |

The flag exists so an authorised deployment can change disclosure policy after
legal/privacy validation, without a code change. Changing it is a policy decision, not a
developer decision; the default ships as `MASKED`.

### 4. Authenticated access is unchanged

Full owner names remain visible per RBAC to:
- the owner of record (their own parcels and certificates),
- `land_officer` and `district_admin` within their district scope,
- `national_admin` system-wide.

Enforcement stays server-side: the public and authenticated paths use **different
response schemas**, not one schema with conditional field population. A public endpoint
cannot accidentally serialise an authenticated projection.

### 5. Rate limiting and logging

Public verification is rate-limited per IP and per lookup value to blunt enumeration.
Every attempt is recorded in `certificate_verifications` with a hashed client IP, the
lookup type and the result. Repeated failed lookups from one source are visible in
reporting.

## Consequences

- The public portal answers the integrity question without becoming an owner directory.
- Two response schemas per verifiable resource must be maintained; the duplication is
  deliberate and is the control that prevents over-disclosure.
- A legitimate owner verifying their own certificate while logged out sees a masked name.
  The verification page therefore explains that signing in shows full details.
- Masking is a presentation-layer control. It does not protect against someone who
  already knows the owner, and it is not an anonymisation guarantee — the ADR does not
  claim otherwise.
- Acceptance criterion AC-19 and the Demo 4 script are updated to assert masking.

## Alternatives considered

- **Full disclosure by default:** rejected by approver direction, and it is the weaker
  default given no confirmed statutory basis.
- **Omit the name entirely (`HIDDEN` as default):** rejected; a masked name lets a
  genuine holder sanity-check that the certificate belongs to the right person.
- **Client-side masking:** rejected; the full value would still be transmitted.
- **Conditional field population in a shared schema:** rejected; one missed branch
  becomes a disclosure bug.
