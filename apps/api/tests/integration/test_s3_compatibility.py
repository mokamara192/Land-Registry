"""S3 COMPATIBILITY GATE.

This suite is the mandatory gate before PR1-M4 document-upload work begins. It
proves, against the live containerised object store, that the exact S3
capabilities the application relies on actually work.

The point of this file: **do not assume boto3 compatibility from API naming
alone.** A provider can expose `generate_presigned_url` and still reject the
signature, ignore the content type, or return the wrong error code. Every
behaviour the application depends on is asserted here.

Run against a running stack:

    docker compose --profile core exec api python -m pytest tests/integration -v

Skipped automatically when no object store is reachable, so the unit suite
still runs in isolation.
"""

from __future__ import annotations

import asyncio
import urllib.error
import urllib.request
from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from app.core.config import Settings, get_settings
from app.services.storage import (
    AccessGrant,
    ObjectNotFoundError,
    ObjectStorageService,
    StorageBucket,
    build_object_key,
    sha256_hex,
)
from app.services.upload_validation import (
    UploadKind,
    UploadRejected,
    validate_upload,
)

# No module-level asyncio mark: pyproject sets `asyncio_mode = "auto"`, so async
# tests are collected automatically. A blanket mark would also be applied to the
# synchronous tests in this file and emit warnings for them.

# A minimal but genuinely valid PDF and PNG, used to exercise magic-byte checks.
PDF_BYTES = b"%PDF-1.7\n1 0 obj<</Type/Catalog>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n"
PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
    b"\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
    b"\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01\r\n-\xb4"
    b"\x00\x00\x00\x00IEND\xaeB`\x82"
)
JPEG_BYTES = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00" + b"\x00" * 32

GRANT = AccessGrant(subject="test-suite", reason="S3 compatibility gate")


def _http_get(url: str, timeout: int = 15) -> tuple[int, bytes, dict[str, str]]:
    """Plain HTTP GET with no SDK involvement.

    Presigned URLs must work for an unauthenticated client holding only the
    URL — that is their entire purpose — so they are exercised here without
    boto3 in the path.
    """
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            return response.status, response.read(), dict(response.headers)
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(), dict(exc.headers or {})


def _http_put(url: str, body: bytes, content_type: str, timeout: int = 15) -> tuple[int, bytes]:
    request = urllib.request.Request(
        url, data=body, method="PUT", headers={"Content-Type": content_type}
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


@pytest.fixture(scope="module")
def settings() -> Settings:
    return get_settings()


@pytest.fixture(scope="module")
def storage(settings: Settings) -> ObjectStorageService:
    service = ObjectStorageService(settings)
    try:
        service._list_buckets_sync()  # reachability probe
    except Exception as exc:
        pytest.skip(f"Object store unreachable, skipping the S3 gate: {type(exc).__name__} {exc}")
    return service


@pytest.fixture
def temp_key() -> Iterator[str]:
    """A unique key per test, cleaned up afterwards."""
    yield build_object_key(StorageBucket.DOCUMENTS, extension="pdf")


# =============================================================================
# 1. Bucket accessibility
# =============================================================================
class TestBucketAccessibility:
    async def test_all_three_buckets_exist(self, storage: ObjectStorageService) -> None:
        names = await storage.list_buckets()
        for bucket in StorageBucket:
            assert storage.bucket_name(bucket) in names

    async def test_buckets_are_logically_separated(self, storage: ObjectStorageService) -> None:
        """Documents, survey photos and certificates must not share a bucket."""
        resolved = {storage.bucket_name(b) for b in StorageBucket}
        assert len(resolved) == 3

    async def test_ensure_buckets_is_idempotent(self, storage: ObjectStorageService) -> None:
        result = await storage.ensure_buckets()
        assert all(state == "present" for state in result.values()), result


# =============================================================================
# 2. Core object operations
# =============================================================================
class TestObjectOperations:
    async def test_put_then_get_round_trips_exact_bytes(
        self, storage: ObjectStorageService, temp_key: str
    ) -> None:
        await storage.put_object(
            StorageBucket.DOCUMENTS, temp_key, PDF_BYTES, content_type="application/pdf"
        )
        try:
            assert await storage.get_object(StorageBucket.DOCUMENTS, temp_key) == PDF_BYTES
        finally:
            await storage.delete_object(StorageBucket.DOCUMENTS, temp_key)

    async def test_put_object_returns_an_etag(
        self, storage: ObjectStorageService, temp_key: str
    ) -> None:
        etag = await storage.put_object(
            StorageBucket.DOCUMENTS, temp_key, PDF_BYTES, content_type="application/pdf"
        )
        try:
            assert etag
        finally:
            await storage.delete_object(StorageBucket.DOCUMENTS, temp_key)

    async def test_head_object_reports_size_and_content_type(
        self, storage: ObjectStorageService, temp_key: str
    ) -> None:
        await storage.put_object(
            StorageBucket.DOCUMENTS, temp_key, PDF_BYTES, content_type="application/pdf"
        )
        try:
            meta = await storage.head_object(StorageBucket.DOCUMENTS, temp_key)
            assert meta.size_bytes == len(PDF_BYTES)
            assert meta.content_type == "application/pdf"
            assert meta.etag
        finally:
            await storage.delete_object(StorageBucket.DOCUMENTS, temp_key)

    async def test_content_type_is_preserved_per_object(
        self, storage: ObjectStorageService
    ) -> None:
        """A PNG must not come back as application/octet-stream."""
        cases = [
            (PNG_BYTES, "image/png", "png"),
            (JPEG_BYTES, "image/jpeg", "jpg"),
            (PDF_BYTES, "application/pdf", "pdf"),
        ]
        for payload, content_type, extension in cases:
            key = build_object_key(StorageBucket.SURVEY_PHOTOS, extension=extension)
            await storage.put_object(
                StorageBucket.SURVEY_PHOTOS, key, payload, content_type=content_type
            )
            try:
                meta = await storage.head_object(StorageBucket.SURVEY_PHOTOS, key)
                assert meta.content_type == content_type, f"{extension} content type was lost"
            finally:
                await storage.delete_object(StorageBucket.SURVEY_PHOTOS, key)

    async def test_user_metadata_round_trips(
        self, storage: ObjectStorageService, temp_key: str
    ) -> None:
        """Document hashes and capture timestamps ride along as metadata."""
        digest = sha256_hex(PDF_BYTES)
        await storage.put_object(
            StorageBucket.DOCUMENTS,
            temp_key,
            PDF_BYTES,
            content_type="application/pdf",
            metadata={"sha256": digest, "prototype": "true"},
        )
        try:
            meta = await storage.head_object(StorageBucket.DOCUMENTS, temp_key)
            lowered = {k.lower(): v for k, v in meta.user_metadata.items()}
            assert lowered.get("sha256") == digest
            assert lowered.get("prototype") == "true"
        finally:
            await storage.delete_object(StorageBucket.DOCUMENTS, temp_key)

    async def test_delete_object_removes_it(
        self, storage: ObjectStorageService, temp_key: str
    ) -> None:
        await storage.put_object(
            StorageBucket.DOCUMENTS, temp_key, PDF_BYTES, content_type="application/pdf"
        )
        assert await storage.object_exists(StorageBucket.DOCUMENTS, temp_key)
        await storage.delete_object(StorageBucket.DOCUMENTS, temp_key)
        assert not await storage.object_exists(StorageBucket.DOCUMENTS, temp_key)

    async def test_objects_are_isolated_between_buckets(
        self, storage: ObjectStorageService
    ) -> None:
        """The same key in two buckets must be two different objects."""
        key = build_object_key(StorageBucket.DOCUMENTS, extension="pdf")
        await storage.put_object(
            StorageBucket.DOCUMENTS, key, PDF_BYTES, content_type="application/pdf"
        )
        try:
            assert not await storage.object_exists(StorageBucket.CERTIFICATES, key)
        finally:
            await storage.delete_object(StorageBucket.DOCUMENTS, key)


# =============================================================================
# 3. Integrity (application level)
# =============================================================================
class TestIntegrity:
    async def test_stored_bytes_match_the_recorded_sha256(
        self, storage: ObjectStorageService, temp_key: str
    ) -> None:
        """The hash recorded at upload must still verify after a round trip.

        This is the property certificate verification depends on, so it is
        checked against the real store rather than assumed.
        """
        expected = sha256_hex(PDF_BYTES)
        await storage.put_object(
            StorageBucket.DOCUMENTS,
            temp_key,
            PDF_BYTES,
            content_type="application/pdf",
            metadata={"sha256": expected},
        )
        try:
            retrieved = await storage.get_object(StorageBucket.DOCUMENTS, temp_key)
            assert sha256_hex(retrieved) == expected
        finally:
            await storage.delete_object(StorageBucket.DOCUMENTS, temp_key)

    async def test_tampering_changes_the_digest(
        self, storage: ObjectStorageService, temp_key: str
    ) -> None:
        original = sha256_hex(PDF_BYTES)
        tampered = PDF_BYTES.replace(b"Catalog", b"Cata1og")
        await storage.put_object(
            StorageBucket.DOCUMENTS, temp_key, tampered, content_type="application/pdf"
        )
        try:
            retrieved = await storage.get_object(StorageBucket.DOCUMENTS, temp_key)
            assert sha256_hex(retrieved) != original
        finally:
            await storage.delete_object(StorageBucket.DOCUMENTS, temp_key)

    async def test_large_payload_round_trips_intact(
        self, storage: ObjectStorageService, temp_key: str
    ) -> None:
        """A multi-megabyte object must survive, not be silently truncated."""
        payload = PDF_BYTES + (b"\x00" * (2 * 1024 * 1024))
        expected = sha256_hex(payload)
        await storage.put_object(
            StorageBucket.DOCUMENTS, temp_key, payload, content_type="application/pdf"
        )
        try:
            retrieved = await storage.get_object(StorageBucket.DOCUMENTS, temp_key)
            assert len(retrieved) == len(payload)
            assert sha256_hex(retrieved) == expected
        finally:
            await storage.delete_object(StorageBucket.DOCUMENTS, temp_key)


# =============================================================================
# 4. Presigned GET
# =============================================================================
class TestPresignedDownload:
    async def test_presigned_get_serves_the_object_without_credentials(
        self, storage: ObjectStorageService, temp_key: str
    ) -> None:
        await storage.put_object(
            StorageBucket.DOCUMENTS, temp_key, PDF_BYTES, content_type="application/pdf"
        )
        try:
            url = await storage.presign_download(StorageBucket.DOCUMENTS, temp_key, GRANT)
            status, body, _ = _http_get(url)
            assert status == 200
            assert body == PDF_BYTES
        finally:
            await storage.delete_object(StorageBucket.DOCUMENTS, temp_key)

    async def test_unsigned_url_is_refused(
        self, storage: ObjectStorageService, temp_key: str, settings: Settings
    ) -> None:
        """Buckets are private: the bare object URL must not serve content."""
        await storage.put_object(
            StorageBucket.DOCUMENTS, temp_key, PDF_BYTES, content_type="application/pdf"
        )
        try:
            bucket = storage.bucket_name(StorageBucket.DOCUMENTS)
            bare = f"{settings.s3_internal_endpoint}/{bucket}/{temp_key}"
            status, body, _ = _http_get(bare)
            assert status in (401, 403), f"anonymous access returned {status}"
            assert body != PDF_BYTES
        finally:
            await storage.delete_object(StorageBucket.DOCUMENTS, temp_key)

    async def test_tampered_signature_is_rejected(
        self, storage: ObjectStorageService, temp_key: str
    ) -> None:
        await storage.put_object(
            StorageBucket.DOCUMENTS, temp_key, PDF_BYTES, content_type="application/pdf"
        )
        try:
            url = await storage.presign_download(StorageBucket.DOCUMENTS, temp_key, GRANT)
            # Flip one character of the signature.
            broken = (
                url[:-1] + ("0" if url[-1] != "0" else "1")
                if "Signature" in url or "X-Amz-Signature" in url
                else url + "&X-Amz-Signature=deadbeef"
            )
            status, body, _ = _http_get(broken)
            assert status in (400, 401, 403), f"tampered signature returned {status}"
            assert body != PDF_BYTES
        finally:
            await storage.delete_object(StorageBucket.DOCUMENTS, temp_key)

    async def test_expired_url_is_rejected(
        self, storage: ObjectStorageService, temp_key: str
    ) -> None:
        """Expiry must actually be enforced, not merely encoded in the URL."""
        await storage.put_object(
            StorageBucket.DOCUMENTS, temp_key, PDF_BYTES, content_type="application/pdf"
        )
        try:
            url = await storage.presign_download(
                StorageBucket.DOCUMENTS, temp_key, GRANT, expires_in=1
            )
            await asyncio.sleep(3)
            status, body, _ = _http_get(url)
            assert status in (400, 401, 403), f"expired URL returned {status}"
            assert body != PDF_BYTES
        finally:
            await storage.delete_object(StorageBucket.DOCUMENTS, temp_key)

    async def test_presign_requires_an_access_grant(
        self, storage: ObjectStorageService, temp_key: str
    ) -> None:
        """A grant cannot be fabricated empty: authorisation must be stated."""
        with pytest.raises(ValueError):
            AccessGrant(subject="", reason="no subject")
        with pytest.raises(ValueError):
            AccessGrant(subject="officer", reason="   ")

    async def test_presign_ttl_respects_the_configured_ceiling(self, settings: Settings) -> None:
        assert 30 <= settings.s3_presign_expiry_seconds <= 900


# =============================================================================
# 5. Presigned PUT
# =============================================================================
class TestPresignedUpload:
    async def test_presigned_put_accepts_an_upload(self, storage: ObjectStorageService) -> None:
        key = build_object_key(StorageBucket.DOCUMENTS, extension="pdf")
        url = await storage.presign_upload(
            StorageBucket.DOCUMENTS, key, GRANT, content_type="application/pdf"
        )
        status, _ = _http_put(url, PDF_BYTES, "application/pdf")
        try:
            assert status in (200, 201, 204), f"presigned PUT returned {status}"
            assert await storage.get_object(StorageBucket.DOCUMENTS, key) == PDF_BYTES
        finally:
            await storage.delete_object(StorageBucket.DOCUMENTS, key)

    async def test_expired_put_url_is_rejected(self, storage: ObjectStorageService) -> None:
        key = build_object_key(StorageBucket.DOCUMENTS, extension="pdf")
        url = await storage.presign_upload(
            StorageBucket.DOCUMENTS, key, GRANT, content_type="application/pdf", expires_in=1
        )
        await asyncio.sleep(3)
        status, _ = _http_put(url, PDF_BYTES, "application/pdf")
        assert status in (400, 401, 403), f"expired PUT URL returned {status}"
        assert not await storage.object_exists(StorageBucket.DOCUMENTS, key)


# =============================================================================
# 6. Presigned POST (capability check only — PR1 does not depend on it)
# =============================================================================
class TestPresignedBrowserPost:
    """PR1 uploads are API-mediated, so presigned POST is not on the critical
    path. It is probed anyway so its availability is a known fact rather than
    an assumption, per the ADR-0012 amendment."""

    async def test_presigned_post_can_be_generated_with_policy_conditions(
        self, storage: ObjectStorageService
    ) -> None:
        key = build_object_key(StorageBucket.DOCUMENTS, extension="pdf")
        try:
            presigned = await storage.presign_browser_upload(
                StorageBucket.DOCUMENTS,
                key,
                GRANT,
                content_type="application/pdf",
                max_bytes=1024 * 1024,
            )
        except Exception as exc:
            pytest.skip(f"Provider does not support presigned POST generation: {exc}")
        assert "url" in presigned
        assert "fields" in presigned
        # The policy must carry the content-type and size conditions.
        assert presigned["fields"].get("Content-Type") == "application/pdf"
        assert "policy" in presigned["fields"]


# =============================================================================
# 7. Error semantics
# =============================================================================
class TestErrorSemantics:
    async def test_missing_object_raises_a_typed_not_found(
        self, storage: ObjectStorageService
    ) -> None:
        """A missing object must be distinguishable from a transport failure."""
        key = build_object_key(StorageBucket.DOCUMENTS, extension="pdf")
        with pytest.raises(ObjectNotFoundError):
            await storage.get_object(StorageBucket.DOCUMENTS, key)

    async def test_head_on_missing_object_raises_not_found(
        self, storage: ObjectStorageService
    ) -> None:
        key = build_object_key(StorageBucket.DOCUMENTS, extension="pdf")
        with pytest.raises(ObjectNotFoundError):
            await storage.head_object(StorageBucket.DOCUMENTS, key)

    async def test_object_exists_returns_false_rather_than_raising(
        self, storage: ObjectStorageService
    ) -> None:
        key = build_object_key(StorageBucket.DOCUMENTS, extension="pdf")
        assert await storage.object_exists(StorageBucket.DOCUMENTS, key) is False

    async def test_bad_credentials_are_rejected(self, settings: Settings) -> None:
        """Authentication failure must fail closed, not fall back to anonymous."""
        from pydantic import SecretStr

        bad = settings.model_copy(
            update={
                "s3_access_key": SecretStr("wrong-access-key"),
                "s3_secret_key": SecretStr("wrong-secret-key"),
            }
        )
        rogue = ObjectStorageService(bad)
        key = build_object_key(StorageBucket.DOCUMENTS, extension="pdf")
        with pytest.raises(Exception) as exc_info:
            await rogue.put_object(
                StorageBucket.DOCUMENTS, key, PDF_BYTES, content_type="application/pdf"
            )
        assert not isinstance(exc_info.value, AssertionError)


# =============================================================================
# 8. Object key hygiene
# =============================================================================
class TestObjectKeyHygiene:
    def test_keys_are_opaque_and_carry_no_personal_data(self) -> None:
        key = build_object_key(StorageBucket.DOCUMENTS, extension="pdf")
        for leak in ("kamara", "mohamed", "+232", "@", "nin", "application-"):
            assert leak not in key.lower()

    def test_keys_are_unique_across_calls(self) -> None:
        keys = {build_object_key(StorageBucket.DOCUMENTS, extension="pdf") for _ in range(200)}
        assert len(keys) == 200

    def test_keys_are_namespaced_by_logical_area(self) -> None:
        assert build_object_key(StorageBucket.CERTIFICATES, extension="pdf").startswith(
            "certificates/"
        )

    def test_key_includes_a_date_partition(self) -> None:
        key = build_object_key(
            StorageBucket.DOCUMENTS,
            extension="pdf",
            occurred_at=datetime(2026, 3, 4, tzinfo=UTC),
        )
        assert "2026/03/04" in key

    def test_key_rejects_a_hostile_extension(self) -> None:
        with pytest.raises(ValueError):
            build_object_key(StorageBucket.DOCUMENTS, extension="../../etc/passwd")


# =============================================================================
# 9. Upload size and type enforcement (application level)
# =============================================================================
class TestApplicationLevelEnforcement:
    """Size and type limits are enforced by the API, not by the object store.

    This is why PR1 uploads are API-mediated: magic-byte sniffing is impossible
    if a client writes straight to storage.
    """

    def test_oversized_document_is_rejected(self) -> None:
        payload = PDF_BYTES + b"\x00" * (11 * 1024 * 1024)
        with pytest.raises(UploadRejected) as exc_info:
            validate_upload(
                payload,
                kind=UploadKind.DOCUMENT,
                declared_content_type="application/pdf",
                document_cap=10 * 1024 * 1024,
                photo_cap=8 * 1024 * 1024,
            )
        assert exc_info.value.code == "file_too_large"

    def test_oversized_photo_is_rejected_at_the_photo_cap(self) -> None:
        payload = JPEG_BYTES + b"\x00" * (9 * 1024 * 1024)
        with pytest.raises(UploadRejected) as exc_info:
            validate_upload(
                payload,
                kind=UploadKind.SURVEY_PHOTO,
                declared_content_type="image/jpeg",
                document_cap=10 * 1024 * 1024,
                photo_cap=8 * 1024 * 1024,
            )
        assert exc_info.value.code == "file_too_large"

    def test_within_limit_upload_is_accepted(self) -> None:
        result = validate_upload(
            PDF_BYTES,
            kind=UploadKind.DOCUMENT,
            declared_content_type="application/pdf",
            document_cap=10 * 1024 * 1024,
            photo_cap=8 * 1024 * 1024,
        )
        assert result.content_type == "application/pdf"
        assert result.sha256 == sha256_hex(PDF_BYTES)

    async def test_enforced_size_limit_prevents_the_store_write(
        self, storage: ObjectStorageService
    ) -> None:
        """End to end: a rejected upload must never reach the object store."""
        payload = PDF_BYTES + b"\x00" * (11 * 1024 * 1024)
        key = build_object_key(StorageBucket.DOCUMENTS, extension="pdf")
        try:
            validated = validate_upload(
                payload,
                kind=UploadKind.DOCUMENT,
                declared_content_type="application/pdf",
                document_cap=10 * 1024 * 1024,
                photo_cap=8 * 1024 * 1024,
            )
            await storage.put_object(
                StorageBucket.DOCUMENTS, key, payload, content_type=validated.content_type
            )
            pytest.fail("Oversized upload was not rejected before reaching storage.")
        except UploadRejected:
            assert not await storage.object_exists(StorageBucket.DOCUMENTS, key)
