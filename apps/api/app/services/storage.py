"""S3-compatible object storage access.

PR1 talks to object storage exclusively through the **S3 API** (ADR-0012). The
provider is an infrastructure choice, not an application one: SeaweedFS today,
and AWS S3, Garage or any other S3-compatible provider by changing environment
variables alone.

Rules this module exists to enforce:

- **No provider-specific anything.** Only standard S3 operations are used. No
  SeaweedFS administrative endpoint is ever called, and no provider URL is ever
  constructed by hand.
- **Buckets are addressed by role, not by name.** Callers pass a
  `StorageBucket`, so the logical separation between private application
  documents and generated certificate artefacts cannot be blurred by a typo,
  and renaming a bucket is a configuration change.
- **Authorisation happens before access is granted.** Issuing a temporary URL
  requires an `AccessGrant`, which a caller can only construct by stating who
  authorised it and why. The type system makes the omission visible.
- **Object keys carry no personal data.** Keys are generated here, from random
  UUIDs, so a key can never leak a name, national ID or phone number.
"""

from __future__ import annotations

import asyncio
import hashlib
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

import boto3
from botocore.client import Config as BotoConfig
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import Settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class StorageBucket(StrEnum):
    """Logical storage areas.

    Separation is deliberate (PR1 security requirement): citizen-submitted
    documents, field survey evidence and generated certificate artefacts live
    in different buckets so an access mistake in one cannot expose another.
    """

    DOCUMENTS = "documents"
    SURVEY_PHOTOS = "survey_photos"
    CERTIFICATES = "certificates"


@dataclass(frozen=True, slots=True)
class AccessGrant:
    """Evidence that the application authorised this specific object access.

    This is not a security mechanism on its own: it cannot verify that a check
    happened. Its purpose is structural — a caller cannot obtain a presigned
    URL without naming the subject and the reason, which makes an unauthorised
    call obvious in review and traceable in the audit log.
    """

    subject: str
    reason: str
    correlation_id: str | None = None

    def __post_init__(self) -> None:
        if not self.subject.strip():
            raise ValueError("AccessGrant.subject is required: name the authorised principal.")
        if not self.reason.strip():
            raise ValueError("AccessGrant.reason is required: state why access was granted.")


@dataclass(frozen=True, slots=True)
class ObjectMetadata:
    """Result of a HEAD on a stored object."""

    key: str
    size_bytes: int
    content_type: str
    etag: str
    last_modified: datetime
    user_metadata: dict[str, str]


class ObjectNotFoundError(Exception):
    """The requested object does not exist."""


def build_object_key(
    bucket: StorageBucket,
    *,
    extension: str,
    occurred_at: datetime | None = None,
) -> str:
    """Generate an opaque object key.

    The key contains a date partition, the logical area and a random UUID.
    It deliberately contains **no** personal data, no application reference
    number and no sequential identifier, so a key reveals nothing about the
    person or parcel it belongs to and cannot be enumerated.
    """
    stamp = (occurred_at or datetime.now(UTC)).strftime("%Y/%m/%d")
    safe_extension = extension.lower().lstrip(".")
    if not safe_extension.isalnum():
        raise ValueError("Object key extension must be alphanumeric.")
    return f"{bucket.value}/{stamp}/{uuid.uuid4()}.{safe_extension}"


def sha256_hex(payload: bytes) -> str:
    """Application-level integrity digest, stored alongside every object."""
    return hashlib.sha256(payload).hexdigest()


class ObjectStorageService:
    """S3 client wrapper. Standard S3 operations only."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._bucket_names: dict[StorageBucket, str] = {
            StorageBucket.DOCUMENTS: settings.s3_bucket_documents,
            StorageBucket.SURVEY_PHOTOS: settings.s3_bucket_photos,
            StorageBucket.CERTIFICATES: settings.s3_bucket_certificates,
        }
        self._client: Any = boto3.client(
            "s3",
            endpoint_url=settings.s3_internal_endpoint,
            aws_access_key_id=settings.s3_access_key.get_secret_value(),
            aws_secret_access_key=settings.s3_secret_key.get_secret_value(),
            region_name=settings.s3_region,
            config=BotoConfig(
                signature_version="s3v4",
                # Path-style addressing: required by most self-hosted S3
                # services, and accepted by AWS.
                s3={"addressing_style": "path"},
                retries={"max_attempts": 3, "mode": "standard"},
                connect_timeout=5,
                read_timeout=30,
            ),
        )

    # ------------------------------------------------------------------
    # Bucket resolution
    # ------------------------------------------------------------------
    def bucket_name(self, bucket: StorageBucket) -> str:
        """Map a logical area to its configured bucket name."""
        return self._bucket_names[bucket]

    # ------------------------------------------------------------------
    # Health and provisioning
    # ------------------------------------------------------------------
    def _list_buckets_sync(self) -> list[str]:
        response = self._client.list_buckets()
        return [b["Name"] for b in response.get("Buckets", [])]

    async def list_buckets(self) -> list[str]:
        return await asyncio.to_thread(self._list_buckets_sync)

    def _ensure_bucket_sync(self, bucket_name: str) -> bool:
        """Create the bucket if absent. Returns True when newly created."""
        try:
            self._client.head_bucket(Bucket=bucket_name)
            return False
        except ClientError as exc:
            code = str(exc.response.get("Error", {}).get("Code", ""))
            if code not in {"404", "NoSuchBucket", "NotFound", "403", "Forbidden"}:
                raise
        self._client.create_bucket(Bucket=bucket_name)
        return True

    async def ensure_buckets(self) -> dict[str, str]:
        """Idempotently provision the buckets this prototype needs.

        The service that owns the objects owns their buckets, which removes the
        need for an init container running a provider-specific CLI.
        """
        results: dict[str, str] = {}
        for bucket in StorageBucket:
            name = self.bucket_name(bucket)
            try:
                created = await asyncio.to_thread(self._ensure_bucket_sync, name)
                results[name] = "created" if created else "present"
            except (ClientError, BotoCoreError) as exc:
                results[name] = "error"
                logger.error(
                    "bucket_provisioning_failed",
                    bucket=name,
                    exception_type=type(exc).__name__,
                )
        logger.info("bucket_provisioning_complete", results=results)
        return results

    # ------------------------------------------------------------------
    # Object operations
    # ------------------------------------------------------------------
    def _put_object_sync(
        self,
        bucket_name: str,
        key: str,
        body: bytes,
        content_type: str,
        metadata: dict[str, str] | None,
    ) -> str:
        response = self._client.put_object(
            Bucket=bucket_name,
            Key=key,
            Body=body,
            ContentType=content_type,
            Metadata=metadata or {},
        )
        return str(response.get("ETag", "")).strip('"')

    async def put_object(
        self,
        bucket: StorageBucket,
        key: str,
        body: bytes,
        *,
        content_type: str = "application/octet-stream",
        metadata: dict[str, str] | None = None,
    ) -> str:
        """Store an object and return its ETag."""
        return await asyncio.to_thread(
            self._put_object_sync, self.bucket_name(bucket), key, body, content_type, metadata
        )

    def _get_object_sync(self, bucket_name: str, key: str) -> bytes:
        try:
            response = self._client.get_object(Bucket=bucket_name, Key=key)
        except ClientError as exc:
            code = str(exc.response.get("Error", {}).get("Code", ""))
            if code in {"NoSuchKey", "404", "NotFound"}:
                raise ObjectNotFoundError(key) from exc
            raise
        return bytes(response["Body"].read())

    async def get_object(self, bucket: StorageBucket, key: str) -> bytes:
        return await asyncio.to_thread(self._get_object_sync, self.bucket_name(bucket), key)

    def _head_object_sync(self, bucket_name: str, key: str) -> ObjectMetadata:
        try:
            response = self._client.head_object(Bucket=bucket_name, Key=key)
        except ClientError as exc:
            code = str(exc.response.get("Error", {}).get("Code", ""))
            if code in {"NoSuchKey", "404", "NotFound"}:
                raise ObjectNotFoundError(key) from exc
            raise
        return ObjectMetadata(
            key=key,
            size_bytes=int(response.get("ContentLength", 0)),
            content_type=str(response.get("ContentType", "")),
            etag=str(response.get("ETag", "")).strip('"'),
            last_modified=response.get("LastModified", datetime.now(UTC)),
            user_metadata={str(k): str(v) for k, v in (response.get("Metadata") or {}).items()},
        )

    async def head_object(self, bucket: StorageBucket, key: str) -> ObjectMetadata:
        return await asyncio.to_thread(self._head_object_sync, self.bucket_name(bucket), key)

    def _delete_object_sync(self, bucket_name: str, key: str) -> None:
        self._client.delete_object(Bucket=bucket_name, Key=key)

    async def delete_object(self, bucket: StorageBucket, key: str) -> None:
        await asyncio.to_thread(self._delete_object_sync, self.bucket_name(bucket), key)

    async def object_exists(self, bucket: StorageBucket, key: str) -> bool:
        try:
            await self.head_object(bucket, key)
            return True
        except ObjectNotFoundError:
            return False

    # ------------------------------------------------------------------
    # Temporary, authorised access
    # ------------------------------------------------------------------
    def _presign_sync(
        self,
        operation: str,
        bucket_name: str,
        key: str,
        expires_in: int,
        extra_params: dict[str, Any] | None = None,
    ) -> str:
        params: dict[str, Any] = {"Bucket": bucket_name, "Key": key}
        if extra_params:
            params.update(extra_params)
        return str(
            self._client.generate_presigned_url(
                operation,
                Params=params,
                ExpiresIn=expires_in,
            )
        )

    async def presign_download(
        self,
        bucket: StorageBucket,
        key: str,
        grant: AccessGrant,
        expires_in: int | None = None,
    ) -> str:
        """Issue a short-lived download URL for an already-authorised request.

        `grant` is mandatory: the caller must state who authorised this and why.
        """
        ttl = expires_in or self._settings.s3_presign_expiry_seconds
        logger.info(
            "presigned_download_issued",
            bucket=bucket.value,
            object_key=key,
            subject=grant.subject,
            reason=grant.reason,
            ttl_seconds=ttl,
        )
        return await asyncio.to_thread(
            self._presign_sync, "get_object", self.bucket_name(bucket), key, ttl
        )

    async def presign_upload(
        self,
        bucket: StorageBucket,
        key: str,
        grant: AccessGrant,
        *,
        content_type: str,
        expires_in: int | None = None,
    ) -> str:
        """Issue a short-lived PUT URL.

        NOTE: PR1 uploads are API-mediated, not direct-to-storage, because the
        API must sniff magic bytes and enforce size limits before an object is
        accepted — neither is possible if the client writes straight to the
        store. This method exists because the capability is part of the S3
        compatibility contract and is the fallback if API-mediated upload
        becomes a bottleneck.
        """
        ttl = expires_in or self._settings.s3_presign_expiry_seconds
        logger.info(
            "presigned_upload_issued",
            bucket=bucket.value,
            object_key=key,
            subject=grant.subject,
            reason=grant.reason,
            ttl_seconds=ttl,
        )
        return await asyncio.to_thread(
            self._presign_sync,
            "put_object",
            self.bucket_name(bucket),
            key,
            ttl,
            {"ContentType": content_type},
        )

    def _presign_post_sync(
        self,
        bucket_name: str,
        key: str,
        expires_in: int,
        fields: dict[str, Any],
        conditions: list[Any],
    ) -> dict[str, Any]:
        return dict(
            self._client.generate_presigned_post(
                Bucket=bucket_name,
                Key=key,
                Fields=fields,
                Conditions=conditions,
                ExpiresIn=expires_in,
            )
        )

    async def presign_browser_upload(
        self,
        bucket: StorageBucket,
        key: str,
        grant: AccessGrant,
        *,
        content_type: str,
        max_bytes: int,
        expires_in: int | None = None,
    ) -> dict[str, Any]:
        """Generate a browser-compatible presigned POST with policy conditions.

        Not used by PR1 (uploads are API-mediated), but generated and tested so
        the capability is a known quantity rather than an assumption.
        """
        ttl = expires_in or self._settings.s3_presign_expiry_seconds
        return await asyncio.to_thread(
            self._presign_post_sync,
            self.bucket_name(bucket),
            key,
            ttl,
            {"Content-Type": content_type},
            [
                {"Content-Type": content_type},
                ["content-length-range", 1, max_bytes],
            ],
        )


_service: ObjectStorageService | None = None


def init_object_storage(settings: Settings) -> ObjectStorageService:
    """Create the process-wide storage service. Idempotent."""
    global _service
    if _service is None:
        _service = ObjectStorageService(settings)
    return _service


def get_object_storage() -> ObjectStorageService:
    if _service is None:
        raise RuntimeError("Object storage not initialised. Call init_object_storage() at startup.")
    return _service
