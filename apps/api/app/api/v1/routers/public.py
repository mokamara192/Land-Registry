"""PR1-M8 public certificate verification (no login).

Read-only and minimised (ADR-0010): no database ids, no storage location, no
ledger diagnostics, masked owner name. Unknown and unissued references get the
same INVALID answer. Rate limited and logged with hashed identifiers only.
The PDF check hashes the upload in memory and discards it.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, File, Request, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.blockchain.gateway import BlockchainGateway, get_gateway
from app.core.config import Settings, get_settings
from app.core.errors import DomainError
from app.db.session import get_session
from app.schemas.certificates import PublicPdfCheckResponse, PublicVerificationResponse
from app.services import public_verification as public
from app.services.storage import ObjectStorageService, get_object_storage
from app.services.upload_validation import detect_content_type

router = APIRouter(prefix="/api/v1/public", tags=["public-verification"])

SessionDependency = Annotated[AsyncSession, Depends(get_session)]
SettingsDependency = Annotated[Settings, Depends(get_settings)]


def gateway_dependency(settings: SettingsDependency) -> BlockchainGateway:
    return get_gateway(settings)


def storage_dependency() -> ObjectStorageService:
    return get_object_storage()


GatewayDependency = Annotated[BlockchainGateway, Depends(gateway_dependency)]
StorageDependency = Annotated[ObjectStorageService, Depends(storage_dependency)]

_RESPONSES: dict[int | str, dict[str, str]] = {
    429: {"description": "Too many verification requests."},
}


class UploadRefused(DomainError):
    http_status = 422

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(message)


def _client(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _view(v: public.PublicCertificateView) -> PublicVerificationResponse:
    return PublicVerificationResponse(
        result=v.result,  # type: ignore[arg-type]
        checked_at=v.checked_at,
        certificate_number=v.certificate_number,
        parcel_ref=v.parcel_ref,
        owner_name=v.owner_name,
        district=v.district,
        community=v.community,
        area_sqm=v.area_sqm,
        registration_date=v.registration_date,
        certificate_date=v.certificate_date,
        valid_from=v.valid_from,
        revoked_on=v.revoked_on,
        superseded_by=v.superseded_by,
        issuing_authority=v.issuing_authority,
        integrity=v.integrity,  # type: ignore[arg-type]
        message=v.message,
        disclaimer=public.PUBLIC_DISCLAIMER,
    )


@router.get(
    "/certificates/{public_id}",
    response_model=PublicVerificationResponse,
    summary="Verify a prototype certificate by its QR / verification reference",
    responses=_RESPONSES,
)
async def verify_by_reference(
    public_id: str,
    request: Request,
    session: SessionDependency,
    settings: SettingsDependency,
    gateway: GatewayDependency,
    storage: StorageDependency,
) -> PublicVerificationResponse:
    view = await public.verify_public(
        session,
        settings,
        gateway,
        storage,
        lookup_type="PUBLIC_REFERENCE",
        value=public_id,
        client=_client(request),
    )
    return _view(view)


@router.get(
    "/certificate-numbers/{certificate_number}",
    response_model=PublicVerificationResponse,
    summary="Verify a prototype certificate by its certificate number",
    responses=_RESPONSES,
)
async def verify_by_number(
    certificate_number: str,
    request: Request,
    session: SessionDependency,
    settings: SettingsDependency,
    gateway: GatewayDependency,
    storage: StorageDependency,
) -> PublicVerificationResponse:
    view = await public.verify_public(
        session,
        settings,
        gateway,
        storage,
        lookup_type="CERTIFICATE_NUMBER",
        value=certificate_number.upper(),
        client=_client(request),
    )
    return _view(view)


@router.post(
    "/certificates/{public_id}/pdf-check",
    response_model=PublicPdfCheckResponse,
    summary="Check that a PDF file is byte-for-byte the issued certificate (not stored)",
    responses={**_RESPONSES, 422: {"description": "Not a PDF, empty, or too large."}},
)
async def pdf_check(
    public_id: str,
    request: Request,
    session: SessionDependency,
    settings: SettingsDependency,
    gateway: GatewayDependency,
    storage: StorageDependency,
    file: Annotated[UploadFile, File(description="The certificate PDF to check")],
) -> PublicPdfCheckResponse:
    # Rate-limit before reading the upload, so refused uploads (422) count too.
    await public.limit_pdf_check(
        session, settings, public_id=public_id[:64], client=_client(request)
    )
    cap = settings.public_pdf_check_max_bytes
    payload = await file.read(cap + 1)
    await file.close()
    if not payload:
        raise UploadRefused("empty_file", "The uploaded file is empty.")
    if len(payload) > cap:
        raise UploadRefused("file_too_large", f"The file exceeds the {cap // 1024} KiB limit.")
    if detect_content_type(payload[:16]) != "application/pdf":
        raise UploadRefused("unsupported_file_type", "Only PDF files can be checked.")
    result = await public.check_pdf(
        session,
        settings,
        gateway,
        storage,
        public_id=public_id[:64],
        payload=payload,
        client=_client(request),
        rate_limited_by_caller=True,
    )
    del payload  # processed transiently, never stored
    return PublicPdfCheckResponse(
        result=result.result,
        certificate_status=result.certificate_status,
        certificate_number=result.certificate_number,
        checked_at=result.checked_at,
        message=result.message,
        disclaimer=public.PUBLIC_DISCLAIMER,
    )
