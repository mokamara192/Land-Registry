# PR2 limitations register

**Status:** Seeded at PR2-M0 (2026-10-26). Updated by every PR2 milestone. Nothing in PR2 is
implemented yet; this register starts with the PR1 limitations PR2 inherits and the
boundaries PR2 sets for itself.

> **PROTOTYPE.** PR2 is a synthetic-data prototype. It is not production ready, not legally
> authoritative, not government approved and not national deployment ready. Legal and
> institutional questions: **LEGAL VALIDATION REQUIRED**
> ([PR2-M0-PLANNING.md](PR2-M0-PLANNING.md) §17).

## 1. Inherited from PR1-RC1 (still open)

Binding detail: [PR1-LIMITATIONS.md](PR1-LIMITATIONS.md).

| Limitation | PR2 plan |
|---|---|
| 7 of 9 local `.env` secrets equal the `.env.example` placeholders (hard deployment boundary) | New PR2 secrets strong from the start; rotation in M12 (decision D-11) |
| `ANDROID NATIVE FIELD VALIDATION PENDING`; Android release build not validated; this machine has no Android SDK and only Java 27 | Install toolchain if D-10 is approved; otherwise remains pending |
| `IOS DEVICE VALIDATION PENDING` (no macOS) | Remains pending |
| SCREEN-READER VALIDATION NOT PERFORMED; no WCAG claim | Automated checks per milestone; manual review planned for M12 |
| In-memory web session store; in-process rate limiting; plain HTTP on localhost | Unchanged unless an ADR replaces them |
| No district scoping; `district_admin` not district-bound | Removed by PR2-M1 (ADR-0019) |
| No user, role or district administration endpoints, although PR1-SCOPE S-12 lists "user/role/district management" (finding F4, PR2-M0-COMPLETION) | Delivered by PR2-M1 |
| No external integrations | MOCK/DISABLED adapters only (ADR-0027) |
| Fabric production HA/DR, PKI/HSM not proven | Out of PR2 |
| Object-storage backup/restore not fully proven | AC2-28 in M12 |
| PR1-M10 F7: one unexplained PostgreSQL crash during testing | Watched (R-14) |

## 2. PR2 boundaries (by design)

- Partial-share transfers, inheritance/succession, multiple parties, subdivision,
  amalgamation, full mortgage/lease/easement lifecycles: **OUT OF PR2 / LEGAL VALIDATION
  REQUIRED** unless separately approved.
- Mortgage/lien, easement and government acquisition notice are placeholder right types.
- No real money, no card data, no real payment, SMS or e-mail provider.
- Durations, thresholds, fees, SLAs and maker-checker switches are configurable prototype
  values, never statutory.
- The system records human decisions on objections and disputes; it never adjudicates.
- Risk flags support human review; they never decide ownership.
- Digitized legacy records never become authoritative without the approval workflow.
- Document `VERIFIED` means checked by a prototype officer, not externally authenticated.
