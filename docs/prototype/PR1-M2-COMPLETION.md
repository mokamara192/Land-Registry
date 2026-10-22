# PR1-M2 completion report — Authentication & roles

**Status: PR1-M2 COMPLETE.** PR1-M1: **COMPLETE — corrective verification passed.**

Final verification sweep: 2026-10-21, against the final working tree, with the API and web
images rebuilt from that tree. PR1-M3 has **not** been started and awaits explicit approval.

## Baseline commit

The verification evidence below corresponds to the source state in the baseline commit
`chore: establish PR1 M0-M2 verified baseline`.

Baseline commit SHA: **`25d4c1af9be782beaa4427d6d29011cccca6fbbc`** (branch `master`, 199
files, the only commit in the repository). A commit cannot contain its own SHA, so this
line was written after the commit and is the one uncommitted change on top of it.

Commit-time checks: secret audit 30/30 passed immediately before committing; `.env` absent
from the commit tree; `e2e-run.out` touched by 0 commits; working tree clean after the
commit. The author identity `SL-DLRBVP PR1 Baseline <pr1-baseline@sl-dlrbvp.invalid>` was
supplied through environment variables, because no Git identity is configured on this
host. No Git config was written.

## Evidence

| Area | Check | Result |
|---|---|---|
| Foundation | Git ignore audit (`git-ignore-audit.ps1`) | **37/37** passed (28 previous + 9 new verification-output patterns) |
| Foundation | Secret audit (`secret-audit.ps1`) | **30/30** passed |
| Foundation | Health/readiness: `pnpm health` (canonical, Python) | **30/30** passed, exit 0 |
| Foundation | Health/readiness: `health-check.ps1` Windows wrapper (PowerShell 5.1) | **30/30** passed, exit 0 |
| Foundation | Health checker on Linux (`python:3.13-slim`, no PowerShell) | All 24 HTTP checks passed; container-state check correctly failed because that container has no Docker CLI |
| Foundation | Keycloak provisioning, run 1 | exit 0, `changes applied: 0`, verified |
| Foundation | Keycloak provisioning, run 2 (idempotency) | exit 0, `changes applied: 0`, verified |
| API | Image rebuilt from the working tree | image `sha256:27b6eb80…1512`; running container uses it; **35/35** baked `.py` files byte-identical to the tree |
| API | `ruff format` one-time run | 35 files left unchanged (diff empty) |
| API | `ruff format --check` | exit 0 — 35 files already formatted |
| API | `ruff check` | exit 0 — all checks passed |
| API | Full pytest suite (unit + real-token integration) | **271 passed, 1 skipped**, exit 0 |
| Web | Image rebuilt from the working tree | image `sha256:a923581d…4d16`; running container uses it |
| Web | typecheck / lint / production build | all exit 0 |
| Web | Browser authentication E2E (`web-auth-e2e.ps1`) | **48/48** passed, including non-vacuous replay refusal with positive control |
| Mobile | typecheck / lint | exit 0 / exit 0 |
| Mobile | Jest | **39/39** passed in 3 suites |
| Mobile | Metro release bundle, Android | exit 0, 1,442,547 bytes |
| Mobile | Metro release bundle, iOS | exit 0, 1,436,694 bytes |

### Identity (subset of the 271 API tests, real Keycloak tokens)

| Group | Passed |
|---|---|
| Real-token claim tests (`test_token_claims.py`: role claims 17, identity claims 26, token addressing 21) | 64 |
| Positive authorisation matrix (`TestCapabilitiesGranted` 5, `TestAreaAccessMatrix` 24) | 29 |
| Negative authorisation matrix (`TestCapabilitiesDenied` 7, `TestPublicSurface` 10) | 17 |
| 401/403 distinction (`TestStatusSemantics`) | 13 |
| Authentication and area authorisation (`test_authentication.py`, incl. `TestRoleBypassAttempts` 5) | 64 |
| No-role authenticated user | covered in all three files: `test_no_role_user_holds_no_application_role`, `test_no_role_user_holds_no_capability_at_all`, `test_authentication_alone_grants_nothing`, `test_no_role_user_is_refused_everywhere` |

The one skip is `test_authentication.py:161`: the audience mapper applies to every scope on
the test client, so a wrong-audience token cannot be minted. Audience rejection is covered
by the forged-token tests.

## Changes made in the final sweep

- **Mobile typecheck defect fixed** without weakening `AuthTokens`. A provider-response
  boundary, `toAuthTokens(ProviderTokenResponse, previous)`, now accepts what AppAuth can
  actually return (absent or null refresh/ID token) and normalises it. A fresh sign-in
  with no refresh token is refused. The tests no longer use any `as unknown as` / partial
  `as Response` cast: they use typed factories, `jest.mocked`, `jest.requireMock<T>` and
  real `Response` objects. 8 tests added (31 → 39).
- **Ruff formatting formalised** as two separate required gates; exact commands in
  `AGENTS.md` §6.1.
- **Cross-platform health check**: `pnpm health` → `run-python.mjs` →
  `health_check.py`. `health-check.ps1` is now only a wrapper.
- **Sensitive artefacts removed**: 62 scratch files deleted from the repository root,
  including `e2e-run.out`, which held an ID token for the synthetic user
  `fatmata.officer`. Treated as compromised. The token had already expired; every Keycloak
  session for that user was terminated through the Admin API (logout returned 204; 0
  sessions remained). None of these files was ever committed. `.gitignore` now excludes
  verification-output patterns, and the git-ignore audit checks them.
- **Browser E2E harness**: the manual cookie jar is retained and documented against being
  "simplified" back to `CookieContainer`. The replay test now fails if no cookie was
  captured, and has a positive control.
- **Documentation** brought in line with the implementation: `SECURITY.md`, `API.md`,
  `SETUP.md`, `PR1-SCOPE.md`, `README.md`, `PLATFORM-VALIDATION.md`, `AGENTS.md`, the ADR
  index, ADR-0013 (verification record), and the new `SESSION-STORE.md`.

## Pending (non-blocking for M2 under ADR-0011)

- Android physical/native build validation: **PENDING**
- iOS physical/native build validation: **PENDING** — `IOS DEVICE VALIDATION PENDING`

Neither platform has been natively built or run. The Metro bundles prove module
resolution and transformation only.

## Accepted PR1 limitation

**PR1 LIMITATION: the web session store is process-local memory and is valid only for the
single-process prototype deployment.** It is not production-ready. Multi-instance
deployment must use a shared server-side session store, and the browser must still never
receive access or refresh tokens. See [`SESSION-STORE.md`](../security/SESSION-STORE.md).

## Environment notes

- Git is not installed on the verification host. Git operations ran via the `git` 2.52.0
  binary in the locally cached `moby/buildkit` image against a bind mount of the
  repository, through a temporary shim outside the repository. No Git config was written.
- PowerShell 7 (`pwsh`) is not installed. The PowerShell scripts ran under Windows
  PowerShell 5.1.
- Network throughput to the npm registry was roughly 10–50 KiB/s. That slowed the
  dependency installs and image builds, but did not affect any result.
