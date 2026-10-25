"""Public (no-login) certificate verification (PR1-M8, ADR-0010, ADR-0016).

* Lookup by the opaque public verification id (the QR code) or by certificate
  number. Lookup by parcel reference is NOT offered: parcel references are
  sequential, and ADR-0010 does not approve a parcel-indexed public lookup.
* The response is the minimised public projection only: masked owner name,
  district/community (no address, no coordinates), area, dates, status and the
  integrity result. Unknown, pending and failed references all return the same
  generic INVALID answer, so the endpoint cannot be used to learn whether an
  unissued certificate exists.
* Every attempt is logged in ``certificate_verifications`` with keyed hashes of
  the client address and the lookup value - never the raw values. The hash key
  is random per API process and never stored.
* Per-client and per-lookup-value rate limits (in-process sliding windows; a
  documented single-instance PR1 limitation).
* The PDF integrity check hashes the uploaded bytes transiently: nothing is
  stored, parsed, rendered or executed.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from fastapi import status
from sqlalchemy.ext.asyncio import AsyncSession

from app.blockchain.certificate_canonical import PROTOTYPE_NOTICE
from app.blockchain.gateway import BlockchainGateway, GatewayError
from app.core.config import Settings
from app.core.errors import DomainError
from app.core.logging import correlation_id_var, get_logger
from app.repositories import certificates as repo
from app.services import certificates as service
from app.services.name_masking import mask_name
from app.services.storage import ObjectStorageService
from app.services.storage import sha256_hex as bytes_sha256

logger = get_logger(__name__)

LookupType = Literal["PUBLIC_REFERENCE", "CERTIFICATE_NUMBER", "PDF_CHECK"]

PUBLIC_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{32}$")
CERTIFICATE_NUMBER_PATTERN = re.compile(
    r"^SLP-[0-9]{4}-[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}$"
)
PUBLIC_DISCLAIMER = (
    f"{PROTOTYPE_NOTICE}. This page reports the status of a synthetic prototype record. "
    "It does not confirm legal ownership of land. LEGAL VALIDATION REQUIRED."
)

_HASH_KEY = secrets.token_bytes(32)


class RateLimited(DomainError):
    code = "rate_limited"
    http_status = status.HTTP_429_TOO_MANY_REQUESTS
    safe_message = "Too many verification requests. Please wait a minute and try again."


class SlidingWindowLimiter:
    """Allow at most `limit` events per `window` seconds per key."""

    def __init__(self) -> None:
        self._events: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str, limit: int, window: float = 60.0) -> bool:
        now = time.monotonic()
        events = self._events[key]
        while events and events[0] <= now - window:
            events.popleft()
        if len(events) >= limit:
            return False
        events.append(now)
        if len(self._events) > 50_000:  # bound memory under a key-spraying flood
            self._events.clear()
        return True

    def reset(self) -> None:
        self._events.clear()


limiter = SlidingWindowLimiter()


def keyed_hash(value: str) -> str:
    return hmac.new(_HASH_KEY, value.encode("utf-8"), hashlib.sha256).hexdigest()


@dataclass(frozen=True, slots=True)
class PublicCertificateView:
    result: str
    checked_at: datetime
    certificate_number: str | None = None
    parcel_ref: str | None = None
    owner_name: str | None = None
    district: str | None = None
    community: str | None = None
    area_sqm: Decimal | None = None
    registration_date: date | None = None
    certificate_date: date | None = None
    valid_from: date | None = None
    revoked_on: date | None = None
    superseded_by: str | None = None
    issuing_authority: str | None = None
    integrity: str | None = None
    message: str = ""


@dataclass(frozen=True, slots=True)
class PdfCheckResult:
    result: Literal["MATCH", "MISMATCH", "INVALID", "UNAVAILABLE"]
    certificate_status: str
    certificate_number: str | None
    checked_at: datetime
    message: str


_MESSAGES = {
    "VALID": "This prototype certificate is currently valid in the prototype registry, and its "
    "ledger integrity record matches.",
    "REVOKED": "This prototype certificate has been REVOKED. Do not rely on it.",
    "SUPERSEDED": "This prototype certificate has been SUPERSEDED by a newer certificate after a "
    "change of the prototype ownership record. Do not rely on it.",
    "UNAVAILABLE": "The integrity of this certificate cannot be confirmed right now. Please try "
    "again later. Do not treat it as valid until it is confirmed.",
    "INVALID": "No valid prototype certificate matches this reference.",
}


def _date_of(value: datetime | None) -> date | None:
    return value.date() if value is not None else None


async def _log(
    session: AsyncSession,
    *,
    lookup_type: LookupType,
    lookup_value: str,
    client: str,
    certificate_id: UUID | None,
    public_result: str,
    internal_result: str | None,
) -> None:
    async with session.begin():
        await repo.insert_verification_log(
            session,
            lookup_type=lookup_type,
            lookup_hash=keyed_hash(f"{lookup_type}:{lookup_value}"),
            client_hash=keyed_hash(f"client:{client}"),
            certificate_id=certificate_id,
            public_result=public_result,
            internal_result=internal_result,
            correlation_id=correlation_id_var.get(),
        )


async def _rate_limit(
    session: AsyncSession, settings: Settings, lookup_type: LookupType, value: str, client: str
) -> None:
    per_client = (
        settings.public_pdf_check_rate_per_minute
        if lookup_type == "PDF_CHECK"
        else settings.public_verify_rate_per_minute
    )
    if not limiter.allow(
        f"c:{lookup_type == 'PDF_CHECK'}:{keyed_hash(client)}", per_client
    ) or not (
        limiter.allow(f"v:{keyed_hash(value)}", settings.public_verify_lookup_rate_per_minute)
    ):
        await _log(
            session,
            lookup_type=lookup_type,
            lookup_value=value,
            client=client,
            certificate_id=None,
            public_result="RATE_LIMITED",
            internal_result=None,
        )
        logger.warning("public_verification_rate_limited", lookup_type=lookup_type)
        raise RateLimited()


async def _find(
    session: AsyncSession, lookup_type: LookupType, value: str
) -> repo.CertificateRow | None:
    async with session.begin():
        if lookup_type == "CERTIFICATE_NUMBER":
            if not CERTIFICATE_NUMBER_PATTERN.fullmatch(value):
                return None
            return await repo.find_by_number(session, value)
        if not PUBLIC_ID_PATTERN.fullmatch(value):
            return None
        return await repo.find_by_public_id(session, value)


def _projection(
    settings: Settings,
    verification: service.CertificateVerification,
    checked_at: datetime,
    successor_number: str | None = None,
) -> PublicCertificateView:
    certificate = verification.certificate
    public = verification.public_status
    if public == "INVALID":
        # Same answer as an unknown reference: nothing about the record leaks.
        return PublicCertificateView(
            result="INVALID", checked_at=checked_at, message=_MESSAGES["INVALID"]
        )
    snapshot: dict[str, Any] = certificate.snapshot
    owners = snapshot.get("owners") or []
    masked = [
        m
        for m in (
            mask_name(o["displayName"], settings.public_owner_name_disclosure) for o in owners
        )
        if m
    ]
    # Integrity result for a currently valid (or unconfirmable) certificate only;
    # for a revoked or superseded one the status itself is the answer.
    integrity = {"VALID": "MATCH", "UNAVAILABLE": "UNAVAILABLE"}.get(public)
    return PublicCertificateView(
        result=public,
        checked_at=checked_at,
        certificate_number=certificate.certificate_number,
        parcel_ref=certificate.parcel_ref,
        owner_name="; ".join(masked) if masked else None,
        district=snapshot.get("districtName"),
        community=snapshot.get("communityName"),
        area_sqm=Decimal(snapshot["areaSqm"]),
        registration_date=date.fromisoformat(snapshot["registrationDate"]),
        certificate_date=date.fromisoformat(snapshot["generatedAt"][:10]),
        valid_from=_date_of(certificate.issued_at),
        revoked_on=_date_of(certificate.revoked_at),
        # ADR-0010: the successor certificate NUMBER (only) lets a holder follow the
        # chain; it is null until the replacement certificate is ISSUED (PR1-M9).
        superseded_by=successor_number if public == "SUPERSEDED" else None,
        issuing_authority=snapshot.get("issuingAuthority"),
        integrity=integrity,
        message=_MESSAGES[public],
    )


async def verify_public(
    session: AsyncSession,
    settings: Settings,
    gateway: BlockchainGateway,
    storage: ObjectStorageService,
    *,
    lookup_type: Literal["PUBLIC_REFERENCE", "CERTIFICATE_NUMBER"],
    value: str,
    client: str,
) -> PublicCertificateView:
    value = value.strip()[:128]
    await _rate_limit(session, settings, lookup_type, value, client)
    checked_at = service._now()
    certificate = await _find(session, lookup_type, value)
    if certificate is None:
        view = PublicCertificateView(
            result="INVALID", checked_at=checked_at, message=_MESSAGES["INVALID"]
        )
        await _log(
            session,
            lookup_type=lookup_type,
            lookup_value=value,
            client=client,
            certificate_id=None,
            public_result="INVALID",
            internal_result="NOT_FOUND",
        )
        return view
    verification = await service.verify_certificate(
        session, settings, gateway, storage, certificate, principal=None, record_audit=False
    )
    successor_number: str | None = None
    if verification.public_status == "SUPERSEDED":
        async with session.begin():
            successor = await repo.find_successor(session, certificate.id)
        successor_number = successor.certificate_number if successor is not None else None
    view = _projection(settings, verification, checked_at, successor_number)
    await _log(
        session,
        lookup_type=lookup_type,
        lookup_value=value,
        client=client,
        certificate_id=certificate.id,
        public_result=view.result,
        internal_result=verification.result,
    )
    return view


async def limit_pdf_check(
    session: AsyncSession, settings: Settings, *, public_id: str, client: str
) -> None:
    """Count a PDF-check request against the limits before its upload is read.

    Every request counts, including uploads later refused as empty, too large or
    not a PDF, so refused uploads cannot be repeated without limit. Raises
    `RateLimited` when a limit is exceeded.
    """
    await _rate_limit(session, settings, "PDF_CHECK", public_id, client)


async def check_pdf(
    session: AsyncSession,
    settings: Settings,
    gateway: BlockchainGateway,
    storage: ObjectStorageService,
    *,
    public_id: str,
    payload: bytes,
    client: str,
    rate_limited_by_caller: bool = False,
) -> PdfCheckResult:
    """Compare the SHA-256 of `payload` with the issued certificate and its ledger record.

    The bytes are hashed in memory and discarded; they are never stored.
    Upload validation (size cap, ``%PDF-`` magic bytes) happens in the router
    before this is called. The router rate-limits *before* reading the upload
    (`limit_pdf_check`) and passes ``rate_limited_by_caller=True`` so a request
    is counted once; direct callers are limited here.
    """
    if not rate_limited_by_caller:
        await _rate_limit(session, settings, "PDF_CHECK", public_id, client)
    checked_at = service._now()
    certificate = await _find(session, "PUBLIC_REFERENCE", public_id)
    supplied = bytes_sha256(payload)
    if certificate is None or certificate.status in ("PREPARING", "PENDING_ANCHOR", "FAILED"):
        await _log(
            session,
            lookup_type="PDF_CHECK",
            lookup_value=public_id,
            client=client,
            certificate_id=certificate.id if certificate else None,
            public_result="INVALID",
            internal_result="NOT_FOUND" if certificate is None else "NOT_ANCHORED",
        )
        return PdfCheckResult("INVALID", "INVALID", None, checked_at, _MESSAGES["INVALID"])
    try:
        ledger = await gateway.get_certificate(f"cert:v1:{certificate.id}")
    except GatewayError:
        ledger = None
        unavailable = True
    else:
        unavailable = False
    status_label = {"ISSUED": "VALID"}.get(certificate.status, certificate.status)
    if unavailable:
        result: Literal["MATCH", "MISMATCH", "INVALID", "UNAVAILABLE"] = "UNAVAILABLE"
        message = "The ledger could not be read, so the file cannot be confirmed right now."
    elif ledger is None:
        result, message, status_label = "INVALID", _MESSAGES["INVALID"], "INVALID"
    else:
        ledger_hash = str(ledger.issuance.raw.get("pdfSha256"))
        if supplied == certificate.pdf_sha256 and supplied == ledger_hash:
            result = "MATCH"
            message = (
                "This file is byte-for-byte identical to the issued prototype certificate."
                if certificate.status == "ISSUED"
                else f"This file is the original certificate file, but the certificate is "
                f"{certificate.status}. Do not rely on it."
            )
        else:
            result = "MISMATCH"
            message = (
                "This file does NOT match the issued certificate. It may have been altered, or it "
                "belongs to a different certificate."
            )
    await _log(
        session,
        lookup_type="PDF_CHECK",
        lookup_value=public_id,
        client=client,
        certificate_id=certificate.id,
        public_result=result,
        internal_result=None if result in ("MATCH", "MISMATCH") else result,
    )
    return PdfCheckResult(result, status_label, certificate.certificate_number, checked_at, message)
