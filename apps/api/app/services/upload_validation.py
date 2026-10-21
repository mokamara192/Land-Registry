"""Upload validation: content-type allowlist, magic bytes and size limits.

Why this lives in the API rather than being delegated to the object store:

The security baseline requires file type to be verified by **magic bytes, not
by extension or by the client's declared Content-Type**, and requires size caps
to be enforced before an object is accepted. Neither is possible if a client
uploads directly to storage with a presigned URL. That is the reason PR1
uploads are API-mediated (see ADR-0012 and `ObjectStorageService.presign_upload`).

This module is the single enforcement point. The endpoints that use it arrive in
PR1-M4; it exists now because the S3 compatibility gate must prove that
application-level size enforcement actually works.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class UploadKind(StrEnum):
    """What is being uploaded. Determines the allowlist and the size cap."""

    DOCUMENT = "document"
    SURVEY_PHOTO = "survey_photo"


#: Allowlisted media types, mapped to the magic-byte prefixes that prove them.
#: Anything not in this table is rejected, whatever the client claims.
_MAGIC_BYTES: dict[str, tuple[bytes, ...]] = {
    "application/pdf": (b"%PDF-",),
    "image/jpeg": (b"\xff\xd8\xff",),
    "image/png": (b"\x89PNG\r\n\x1a\n",),
}

_ALLOWED_BY_KIND: dict[UploadKind, frozenset[str]] = {
    # Deeds, identity documents and supporting paperwork.
    UploadKind.DOCUMENT: frozenset({"application/pdf", "image/jpeg", "image/png"}),
    # Field evidence is always a photograph; a PDF here means something is wrong.
    UploadKind.SURVEY_PHOTO: frozenset({"image/jpeg", "image/png"}),
}

_EXTENSION_BY_TYPE: dict[str, str] = {
    "application/pdf": "pdf",
    "image/jpeg": "jpg",
    "image/png": "png",
}

#: Longest magic-byte prefix we need to inspect.
MAGIC_BYTE_PEEK = 16


class UploadRejected(Exception):
    """An upload failed validation.

    `code` is a stable, client-safe reason. The message never echoes file
    content and never names a server path.
    """

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(message)


@dataclass(frozen=True, slots=True)
class ValidatedUpload:
    """A payload that passed every check."""

    kind: UploadKind
    content_type: str
    extension: str
    size_bytes: int
    sha256: str


def max_bytes_for(kind: UploadKind, *, document_cap: int, photo_cap: int) -> int:
    """Resolve the configured cap for an upload kind."""
    return document_cap if kind is UploadKind.DOCUMENT else photo_cap


def detect_content_type(payload: bytes) -> str | None:
    """Identify a payload by its magic bytes. Returns None when unrecognised."""
    for media_type, prefixes in _MAGIC_BYTES.items():
        if any(payload.startswith(prefix) for prefix in prefixes):
            return media_type
    return None


def validate_upload(
    payload: bytes,
    *,
    kind: UploadKind,
    declared_content_type: str,
    document_cap: int,
    photo_cap: int,
) -> ValidatedUpload:
    """Validate an upload, or raise `UploadRejected`.

    Checks, in order:

    1. Not empty.
    2. Within the configured size cap for this kind.
    3. Magic bytes identify a type we allow at all.
    4. That type is permitted for this kind of upload.
    5. The client's declared type matches what the bytes actually are.

    Step 5 matters: a client declaring `image/jpeg` while uploading a PDF is
    either broken or probing, and either way the bytes decide.
    """
    from app.services.storage import sha256_hex

    if not payload:
        raise UploadRejected("empty_file", "The uploaded file is empty.")

    cap = max_bytes_for(kind, document_cap=document_cap, photo_cap=photo_cap)
    if len(payload) > cap:
        raise UploadRejected(
            "file_too_large",
            f"The file exceeds the {cap // (1024 * 1024)} MB limit for this upload type.",
        )

    actual_type = detect_content_type(payload[:MAGIC_BYTE_PEEK])
    if actual_type is None:
        raise UploadRejected(
            "unsupported_file_type",
            "The file type is not supported. Allowed types are PDF, JPEG and PNG.",
        )

    permitted = _ALLOWED_BY_KIND[kind]
    if actual_type not in permitted:
        raise UploadRejected(
            "file_type_not_allowed_here",
            f"A {actual_type} file cannot be used for a {kind.value.replace('_', ' ')}.",
        )

    normalised_declared = declared_content_type.split(";")[0].strip().lower()
    if normalised_declared and normalised_declared != actual_type:
        raise UploadRejected(
            "content_type_mismatch",
            "The file content does not match the declared content type.",
        )

    return ValidatedUpload(
        kind=kind,
        content_type=actual_type,
        extension=_EXTENSION_BY_TYPE[actual_type],
        size_bytes=len(payload),
        sha256=sha256_hex(payload),
    )
