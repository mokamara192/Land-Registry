# ADR-0012 — S3-compatible object storage: SeaweedFS replaces MinIO

**Status:** **Accepted** (approved 2026-10-08 with a version amendment and a mandatory
compatibility gate)
**Date:** 2026-10-08 · **Milestone:** PR1-M1 · **Supersedes:** the MinIO assumption in
`PR1-M0-PLANNING.md` §8

> **Pinned image (tested):**
> `chrislusf/seaweedfs:4.48@sha256:4e61d15fd35994cb1e43e1e553dff106794841fd9a99ade2fc8c8bfce4d7872d`
> Build string `version 30GB 4.48 530be3e37 linux amd64`. See §Version history.

## Context

PR1-M0 confirmed MinIO as the object store, following the master requirement:

> "Use MinIO or another S3-compatible object storage solution."

At PR1-M1 implementation, MinIO's container images could not be pulled:

```
docker pull minio/minio:latest
  -> pull access denied for minio/minio, repository does not exist
docker pull quay.io/minio/minio:latest
  -> 401 UNAUTHORIZED
```

This is not a transient registry fault. MinIO archived its community edition and withdrew
its public images: binaries and images stopped publishing around October 2025, the project
entered maintenance mode in December 2025, was marked unmaintained in February 2026, was
archived in April 2026, and the `minio/minio` and `minio/mc` Docker Hub repositories were
deleted in September 2026. IBM has published guidance for products affected by the Quay
removal.

Sources:
[Atlas of the removal timeline](https://pinggy.io/blog/minio_archived_self_hosted_s3_alternatives/) ·
[IBM support note on the Quay registry removal](https://www.ibm.com/support/pages/node/7289585) ·
[Grafana Mimir issue recording the Docker Hub deletion](https://github.com/grafana/mimir/issues/16608) ·
[Apache Sedona issue confirming the 404/UNAUTHORIZED behaviour](https://github.com/apache/sedona/issues/3355).
Content was rephrased for compliance with licensing restrictions.

A dependency that cannot be pulled makes the PR1-M1 exit criterion unreachable, and
shipping an archived, unmaintained store would violate the project's own rule against
deprecated dependencies.

## Decision

**Use SeaweedFS as the local development object store, accessed exclusively through the
S3 API.**

| Item | Value |
|---|---|
| Image | `chrislusf/seaweedfs:4.48@sha256:4e61d15f…72d` (version **and** digest pinned; never `latest`) |
| Mode | `weed server -s3 -filer` (master, volume, filer and S3 gateway in one container) |
| S3 endpoint | `http://objectstore:8333` inside the network, `http://localhost:8333` on the host |
| Credentials | Static S3 identity in `infrastructure/docker/objectstore/s3-config.json`, matched to `S3_ACCESS_KEY` / `S3_SECRET_KEY` |
| Client | `boto3` with `signature_version=s3v4` and path-style addressing |

**The S3 API is the contract, not SeaweedFS.** Consequences of that choice:

1. `ObjectStorageService` uses only standard S3 operations: `list_buckets`, `head_bucket`,
   `create_bucket`, `put_object`, `get_object`, `delete_object`,
   `generate_presigned_url`. No SeaweedFS-specific API is used anywhere.
2. Switching to AWS S3, or to any other S3-compatible provider, is an environment-variable
   change. The endpoint, region and credentials are already configuration.
3. Buckets are provisioned by the API at startup
   (`ObjectStorageService.ensure_buckets`), idempotently, rather than by an init
   container running a vendor CLI. This removed the `mc` dependency entirely and puts
   bucket ownership in the service that owns the objects.

### Evaluation

| Option | Verdict | Reasoning |
|---|---|---|
| MinIO | **Not available** | Community edition archived; images withdrawn from Docker Hub and Quay. Verified by failed pulls. |
| An older pinned MinIO tag | **Rejected** | Access is denied at the repository level, not per tag. Even if a mirror existed, the code would be unmaintained and unpatched. |
| MinIO commercial (AIStor) | **Rejected for PR1** | Licensed product; inappropriate for a prototype and would block anyone reproducing the build. |
| **SeaweedFS 3.97** | **Selected** | Pullable and verified running; actively maintained since 2015; single container for a dev footprint; S3 gateway supports SigV4 and presigned URLs, which the security model depends on. |
| Garage v2.1.0 | **Viable runner-up** | Pullable and verified. Rejected only because it needs a cluster-layout assign/apply step and CLI key creation before first use, which is more moving parts in a dev bootstrap. Reconsider if SeaweedFS's S3 surface proves limiting. |
| RustFS | **Rejected** | Too new to depend on. |
| Ceph RADOS gateway | **Rejected** | Far too heavy for a prototype. |
| LocalStack S3 | **Rejected** | A test double, not a store; wrong tool for a system of record for documents. |

## Consequences

- PR1-M1 completes: object storage is up, the three prototype buckets are provisioned and
  readiness reports `3/3 prototype buckets present`.
- The mandated-stack row in `PR1-M0-PLANNING.md` §8 changes from "MinIO" to
  "SeaweedFS (S3-compatible)". The *requirement* — S3-compatible object storage — is
  unchanged and was always written to permit this.
- Environment variables were renamed `MINIO_*` → `S3_*`, which is the honest naming now
  that the store is interchangeable.
- Presigned URL behaviour must be verified against SeaweedFS specifically before PR1-M4
  relies on it for document download. **Not yet verified:** no object is uploaded before
  M4, so `generate_presigned_url` has not been exercised end to end. This is recorded as a
  PR1-M4 entry criterion rather than assumed to work.
- SeaweedFS's S3 implementation is broad but not identical to AWS S3. Anything beyond the
  basic object operations listed above needs checking before use. Bucket policies, object
  locking, versioning and lifecycle rules are **not** assumed available.
- Production storage remains an open decision. Nothing here commits the production system
  to SeaweedFS; the S3 API boundary is what preserves that freedom.

## Version history

Images are pinned by **tag and digest**. `latest` is never used in development or
integration configuration. The same rule was applied to PostGIS and Keycloak at the same
time, for the same reason.

| Date | Version | Digest | Outcome |
|---|---|---|---|
| 2026-10-08 | 3.97 | not pinned by digest | First working configuration. Superseded the same day. |
| 2026-10-08 | **4.48** | `sha256:4e61d15fd35994cb1e43e1e553dff106794841fd9a99ade2fc8c8bfce4d7872d` | **Current.** Upstream current stable (released 2026-09-28). Full M1 readiness suite re-run and passed; 35/35 S3 compatibility gate tests passed. |

### Notes on the 3.97 → 4.48 upgrade

A full major version bump, so it was verified rather than assumed:

- Every `weed server` flag the compose file uses still exists in 4.48: `-dir`, `-filer`,
  `-s3`, `-s3.port`, `-s3.config`, `-volume.max`, `-master.volumeSizeLimitMB`.
- The `s3-config.json` identity schema is unchanged and was accepted without edits.
- The object store volume was **recreated** for the upgrade rather than migrated. That is
  acceptable because PR1 holds only synthetic data and no object survives a milestone;
  a production upgrade would require a migration plan.
- No incompatibility was found, so no downgrade was needed.

Current pins for the other infrastructure images:

| Image | Tag | Digest |
|---|---|---|
| PostGIS | `16-3.5` | `sha256:94146ac37bc61e2322f88016056c5920729cb8c64c8542ed590af8fc2abdac07` |
| Keycloak | `26.8.0` | `sha256:b0f60d489d51c5d113390bdf5461d4c06e6051be026c05549f2e1e10ec352bcc` |

### Re-evaluation procedure

Before each milestone that touches storage: check the current upstream stable release,
prefer it unless a documented incompatibility requires otherwise, pin tag and digest,
re-run `tests/integration/test_s3_compatibility.py` plus the M1 readiness suite, and add a
row above. If an upgrade genuinely breaks something, document the failure and retain the
last verified version — never downgrade silently.

---

## S3 compatibility gate

**Mandatory before PR1-M4 document-upload work begins.** Implemented as
`apps/api/tests/integration/test_s3_compatibility.py`, run against the live store:

```
docker compose --profile core exec api python -m pytest tests/integration -q
```

The suite exists because API naming proves nothing: a provider can expose
`generate_presigned_url` and still reject the signature, discard the content type, or
return the wrong error code. Presigned URLs are exercised with a plain HTTP client and no
SDK in the path, because that is how a browser or mobile client will use them.

### Result: 35/35 passing on 4.48, verified 2026-10-08

| Required capability | Verified | How |
|---|---|---|
| Bucket accessibility | ✅ | All three buckets listed; logical separation asserted; `ensure_buckets` idempotent |
| `PutObject` | ✅ | Round-trip byte equality, ETag returned |
| `GetObject` | ✅ | Exact bytes returned, including a 2 MB payload |
| `HeadObject` | ✅ | Size, content type and ETag reported |
| `DeleteObject` | ✅ | Object absent afterwards |
| Object metadata | ✅ | User metadata (`sha256`) round-trips |
| Content-type preservation | ✅ | PDF, JPEG and PNG each return their own type, not `octet-stream` |
| SHA-256 integrity (application level) | ✅ | Digest recorded at write still verifies after read; tampering changes it |
| Presigned GET | ✅ | Served to an unauthenticated plain-HTTP client |
| Presigned PUT | ✅ | Upload accepted, object readable afterwards |
| URL expiration | ✅ | 1-second TTL rejected after 3 seconds, for both GET and PUT |
| Invalid/expired signature rejection | ✅ | Tampered signature returns 400/401/403 and no content |
| Authentication failure | ✅ | Wrong credentials fail closed; no anonymous fallback |
| Object-not-found behaviour | ✅ | Typed `ObjectNotFoundError`, distinguishable from a transport fault |
| Upload size enforcement (application/API level) | ✅ | Over-cap payload rejected *before* reaching the store; separate document and photo caps |
| Anonymous access refused | ✅ | Bare object URL returns 401/403 — buckets are genuinely private |
| Object key hygiene | ✅ | Keys opaque, unique, namespaced, date-partitioned; hostile extension rejected |

### Presigned POST

Generation with policy conditions (content type plus `content-length-range`) **works** on
4.48 and is covered by a test. PR1 does **not** depend on it: uploads are API-mediated.

### Why uploads are API-mediated, not direct-to-storage

The security baseline requires file type to be verified by magic bytes rather than by
extension or the client's declared `Content-Type`, and requires size caps enforced before
an object is accepted. Neither is possible if the client writes straight to the object
store. So PR1 routes uploads through the API, where
`app/services/upload_validation.py` is the single enforcement point.

Presigned PUT and POST remain tested and available as the documented fallback if
API-mediated upload becomes a bottleneck.

---

## Upload architecture fallback order

If a presigned operation required by PR1 fails, the application is **not** redesigned
around provider-specific behaviour. In order:

1. Resolve the configuration or addressing incompatibility while keeping standard S3
   semantics (for example path-style addressing, or SigV4 region handling).
2. Use API-mediated uploads, if that satisfies the security and performance requirements —
   which for PR1 it does, so this is already the chosen design.
3. Swap the containerised S3 provider behind the existing abstraction. Garage v2.1.0 is
   verified pullable and is the evaluated fallback.

The rest of the application is unaffected in every case.

---

## Provider portability controls

One storage abstraction, `app/services/storage.py`. Enforced properties:

| Control | Mechanism |
|---|---|
| No provider-specific APIs | Only standard S3 operations are called. No SeaweedFS administrative endpoint appears anywhere in application code. |
| No hand-built provider URLs | Temporary access is only ever obtained from `presign_download` / `presign_upload`; services never concatenate an endpoint and a key. |
| Buckets addressed by role | Callers pass a `StorageBucket` enum (`DOCUMENTS`, `SURVEY_PHOTOS`, `CERTIFICATES`), never a bucket name. Renaming a bucket is a configuration change. |
| Configuration-only provider swap | Endpoint, region, credentials and bucket names are all `S3_*` environment variables. |

Switching SeaweedFS → Garage → AWS S3 → another compatible provider is an
infrastructure and configuration change, not a business-logic change.

---

## PR1 security properties

| Requirement | How it is met |
|---|---|
| Buckets private by default | No public-read policy is ever set. Verified: an unsigned object URL returns 401/403. |
| No anonymous document access | Same test. Every download requires a presigned URL. |
| Credentials outside Git | `S3_ACCESS_KEY` / `S3_SECRET_KEY` come from `.env`, which is git-ignored; `.env.example` holds placeholders. |
| Short-lived access URLs | `S3_PRESIGN_EXPIRY_SECONDS`, default 300, validated to the range 30–900. Expiry enforcement is tested. |
| Object keys reveal no personal data | Keys are generated by `build_object_key`: `<area>/<yyyy/mm/dd>/<uuid4>.<ext>`. No name, national ID, contact detail, reference number or sequential ID. Tested. |
| Authorisation before temporary access | `presign_download` and `presign_upload` require an `AccessGrant`, which cannot be constructed without naming the authorised subject and the reason. Both are logged with the correlation ID. This is a structural control, not a substitute for the role check in the owning service. |
| Public verification assets separated | `CERTIFICATES` is a distinct bucket from `DOCUMENTS` and `SURVEY_PHOTOS`. Verified that the same key in two buckets is two different objects. |
| No sensitive file metadata on public endpoints | Public verification returns the minimised projection in ADR-0010. Object keys, sizes, ETags and user metadata are never part of it. |

---

## Approver confirmation

**Approved 2026-10-08:** SeaweedFS is the S3-compatible object-storage implementation for
PR1, with these conditions, all now satisfied:

1. Application code depends on the S3 API contract, not on SeaweedFS-specific APIs —
   enforced as described under *Provider portability controls*.
2. `boto3`, `S3_*` configuration names, standard bucket/object operations and
   provider-neutral interfaces retained.
3. Garage remains an **evaluated fallback**, not an active dependency. It is not
   referenced by any compose profile or configuration.
4. The current stable release is pinned by tag and digest, re-verified, and recorded in
   *Version history*.
5. The S3 compatibility gate exists, passes, and blocks PR1-M4 upload work until it does.
