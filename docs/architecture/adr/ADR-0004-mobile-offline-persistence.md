# ADR-0004 — Encrypted SQLite (SQLCipher via OP-SQLite) for offline survey data

**Status:** Accepted · **Date:** 2026-10-08 · **Milestone:** PR1-M0

## Context

Offline-first field surveying is a mandatory requirement. Surveyors must capture GPS
points, photos and notes with no connectivity, persist them across app restarts, and sync
later with retry and conflict detection. Local storage must be encrypted. The master
requirements ask for a documented choice among SQLite, SQLCipher, Realm and WatermelonDB.

## Decision

Use **SQLite accessed through OP-SQLite with SQLCipher (AES-256) encryption at rest**,
plus a purpose-built outbox queue for synchronisation.

Key management: a random 256-bit passphrase is generated on first launch and stored in
the OS keystore/keychain via `react-native-keychain` with device-only, unlocked-access
protection. The key is never written to AsyncStorage, bundled in JS, or logged.

## Evaluation

| Option | Verdict | Reasoning |
|---|---|---|
| Realm | Rejected | MongoDB announced deprecation of the Atlas Device SDKs in September 2024, with end-of-life on 30 September 2025. Building on a sunset SDK conflicts with the requirement to avoid deprecated packages. |
| WatermelonDB | Rejected for PR1 | Good React Native performance and a built-in sync protocol, but encryption at rest is not an officially supported first-class feature, and encrypted local storage is mandatory here. |
| Plain unencrypted SQLite | Rejected | Fails the encryption requirement. |
| Hosted sync platforms (PowerSync, RxDB + service) | Rejected | Adds a sync backend outside the mandated stack and moves conflict authority away from the FastAPI service. |
| **SQLite + SQLCipher via OP-SQLite** | **Selected** | Actively maintained JSI binding with strong performance; SQLCipher support is available in the OP-SQLite package; AES-256 at rest; raw SQL suits ordered point sequences and geometry staging; sync semantics stay under our control and remain server-authoritative. |

Sources consulted for currency:
[Atlas Device SDKs deprecation](https://www.mongodb.com/docs/atlas/device-sdks/deprecation) ·
[realm-js deprecation statement](https://github.com/realm/realm-js/blob/main/DEPRECATION.md) ·
[SQLCipher support in OP-SQLite](https://releases.powersync.com/announcements/announcing-sqlcipher-support) ·
[Zetetic SQLCipher for React Native](https://www.zetetic.net/sqlcipher/react-native/).
Content was rephrased for compliance with licensing restrictions.

## Sync design (summary)

- Local tables: `survey_tasks`, `survey_points_local`, `survey_photos_local`,
  `survey_notes_local`, `outbox`, `sync_meta`.
- Typed, ordered outbox jobs: `UPLOAD_PHOTO` → `SYNC_SURVEY` → `SUBMIT_SURVEY`.
- Exponential backoff with jitter: 5s, 15s, 60s, 5m, 30m, hourly to a 24h cap; triggered
  by connectivity regain, app foreground and a periodic timer. Jobs never silently drop.
- Idempotency key = `client_survey_uuid + job_type + content_hash`; the server replays the
  original result, so retry storms cannot duplicate surveys.
- Optimistic concurrency via a server `version` per task; mismatch returns `409` with the
  server state. Reassignment, cancellation and two-device edits each have an explicit
  conflict state. No silent overwrite in either direction.
- Sync status surface with five states: `OFFLINE`, `PENDING (n)`, `SYNCING`, `SYNCED`,
  `ATTENTION (n)`.

Full detail: `docs/prototype/PR1-M0-PLANNING.md` §14.

## Consequences

- No ORM convenience layer; local data access is hand-written SQL behind repositories,
  with local schema migrations to maintain.
- No off-the-shelf sync engine, so conflict and retry logic is our responsibility and
  must be explicitly tested (forced duplicate retry is an acceptance criterion).
- Losing the keystore key makes local data unrecoverable; this is the intended security
  property, so unsynced work is flagged prominently in the UI.
- Requires a development build; SQLCipher cannot be used under Expo Go.
