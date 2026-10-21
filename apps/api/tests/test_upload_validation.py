"""Upload validation unit tests.

Type is decided by magic bytes, never by the file extension or the client's
declared Content-Type. These tests encode that rule.
"""

from __future__ import annotations

import pytest
from app.services.upload_validation import (
    UploadKind,
    UploadRejected,
    detect_content_type,
    validate_upload,
)

PDF = b"%PDF-1.7\ntrailer<</Root 1 0 R>>\n%%EOF\n"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00" + b"\x00" * 32
GIF = b"GIF89a" + b"\x00" * 32
ZIP = b"PK\x03\x04" + b"\x00" * 32
ELF = b"\x7fELF" + b"\x00" * 32

CAPS = {"document_cap": 10 * 1024 * 1024, "photo_cap": 8 * 1024 * 1024}


class TestMagicByteDetection:
    @pytest.mark.parametrize(
        ("payload", "expected"),
        [(PDF, "application/pdf"), (PNG, "image/png"), (JPEG, "image/jpeg")],
    )
    def test_recognises_allowed_types(self, payload: bytes, expected: str) -> None:
        assert detect_content_type(payload) == expected

    @pytest.mark.parametrize("payload", [GIF, ZIP, ELF, b"plain text", b""])
    def test_rejects_everything_else(self, payload: bytes) -> None:
        assert detect_content_type(payload) is None


class TestTypeEnforcement:
    def test_accepts_a_valid_pdf_document(self) -> None:
        result = validate_upload(
            PDF, kind=UploadKind.DOCUMENT, declared_content_type="application/pdf", **CAPS
        )
        assert result.content_type == "application/pdf"
        assert result.extension == "pdf"

    def test_rejects_an_executable_renamed_as_a_pdf(self) -> None:
        """The decisive check: content, not the client's claim."""
        with pytest.raises(UploadRejected) as exc_info:
            validate_upload(
                ELF, kind=UploadKind.DOCUMENT, declared_content_type="application/pdf", **CAPS
            )
        assert exc_info.value.code == "unsupported_file_type"

    def test_rejects_a_zip_archive(self) -> None:
        with pytest.raises(UploadRejected) as exc_info:
            validate_upload(
                ZIP, kind=UploadKind.DOCUMENT, declared_content_type="application/zip", **CAPS
            )
        assert exc_info.value.code == "unsupported_file_type"

    def test_rejects_a_pdf_submitted_as_a_survey_photo(self) -> None:
        """Field evidence must be a photograph."""
        with pytest.raises(UploadRejected) as exc_info:
            validate_upload(
                PDF,
                kind=UploadKind.SURVEY_PHOTO,
                declared_content_type="application/pdf",
                **CAPS,
            )
        assert exc_info.value.code == "file_type_not_allowed_here"

    def test_rejects_a_mismatch_between_content_and_declared_type(self) -> None:
        with pytest.raises(UploadRejected) as exc_info:
            validate_upload(
                PNG, kind=UploadKind.DOCUMENT, declared_content_type="application/pdf", **CAPS
            )
        assert exc_info.value.code == "content_type_mismatch"

    def test_tolerates_a_charset_parameter_on_the_declared_type(self) -> None:
        result = validate_upload(
            PNG,
            kind=UploadKind.SURVEY_PHOTO,
            declared_content_type="image/png; charset=binary",
            **CAPS,
        )
        assert result.content_type == "image/png"

    def test_rejects_an_empty_file(self) -> None:
        with pytest.raises(UploadRejected) as exc_info:
            validate_upload(
                b"", kind=UploadKind.DOCUMENT, declared_content_type="application/pdf", **CAPS
            )
        assert exc_info.value.code == "empty_file"


class TestSizeEnforcement:
    def test_document_cap_is_enforced(self) -> None:
        payload = PDF + b"\x00" * (10 * 1024 * 1024)
        with pytest.raises(UploadRejected) as exc_info:
            validate_upload(
                payload, kind=UploadKind.DOCUMENT, declared_content_type="application/pdf", **CAPS
            )
        assert exc_info.value.code == "file_too_large"

    def test_photo_cap_is_lower_than_the_document_cap(self) -> None:
        """A 9 MB JPEG is fine as a document but too large as a survey photo."""
        payload = JPEG + b"\x00" * (9 * 1024 * 1024)
        with pytest.raises(UploadRejected):
            validate_upload(
                payload,
                kind=UploadKind.SURVEY_PHOTO,
                declared_content_type="image/jpeg",
                **CAPS,
            )
        accepted = validate_upload(
            payload, kind=UploadKind.DOCUMENT, declared_content_type="image/jpeg", **CAPS
        )
        assert accepted.size_bytes == len(payload)

    def test_rejection_message_does_not_leak_internals(self) -> None:
        payload = PDF + b"\x00" * (11 * 1024 * 1024)
        with pytest.raises(UploadRejected) as exc_info:
            validate_upload(
                payload, kind=UploadKind.DOCUMENT, declared_content_type="application/pdf", **CAPS
            )
        message = exc_info.value.message.lower()
        for leak in ("/app", "traceback", "bucket", "s3", "sql"):
            assert leak not in message
