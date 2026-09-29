from typing import Annotated
from uuid import UUID

from botocore.exceptions import BotoCoreError, ClientError
from cryptography.exceptions import InvalidSignature
from fastapi import APIRouter, Depends, Header, Path, Request
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from app.core.contracts import ERROR_RESPONSES
from app.core.errors import ServiceError, unavailable
from app.modules.field import models as m
from app.modules.field.service import RetryState
from app.modules.identity.routes import authenticated
from app.modules.identity.tokens import Identity

router = APIRouter(prefix="/api/v1/field", tags=["field"], responses=ERROR_RESPONSES)
Actor = Annotated[Identity, Depends(authenticated)]


def service(request: Request):
    value = getattr(request.app.state, "field", None)
    if value is None:
        raise unavailable()
    return value


def reply(request, call):
    try:
        result = call()
        return dict(success=True, data=result, correlationId=request.state.correlation_id)
    except (ValueError, InvalidSignature) as error:
        raise ServiceError(
            422, "INVALID_FIELD_EVIDENCE", "Evidence validation failed. Saved work is retained."
        ) from error
    except (RetryState, OSError, BotoCoreError, ClientError) as error:
        raise unavailable() from error


@router.get("/assignments", response_model=m.Envelope[m.Assignments])
def assignments(request: Request, identity: Actor, after: UUID | None = None):
    return reply(
        request,
        lambda: service(request).execute(
            identity, "ASSIGNMENTS", {"after": str(after) if after else None}
        ),
    )


@router.post("/devices/challenge", response_model=m.Envelope[m.Challenge])
def challenge(body: m.DeviceChallenge, request: Request, identity: Actor):
    return reply(request, lambda: service(request).challenge(identity, body))


@router.post("/devices/enroll", response_model=m.Envelope[m.Device])
def enroll(body: m.DeviceEnrollment, request: Request, identity: Actor):
    return reply(
        request, lambda: service(request).enroll(identity, body, request.state.correlation_id)
    )


@router.post("/surveys/{survey_id}/grant", response_model=m.Envelope[m.OfflineGrant])
def grant(survey_id: UUID, body: m.GrantRequest, request: Request, identity: Actor):
    return reply(
        request,
        lambda: service(request).grant(identity, survey_id, body, request.state.correlation_id),
    )


@router.post("/uploads", response_model=m.Envelope[m.UploadStatus])
def upload(body: m.UploadRequest, request: Request, identity: Actor):
    return reply(
        request,
        lambda: service(request).execute(identity, "UPLOAD_START", body.model_dump(mode="json")),
    )


class ChunkReceipt(m.Closed):
    completedLength: m.IntegerText


@router.put("/uploads/{upload_id}/chunks/{offset}", response_model=m.Envelope[ChunkReceipt])
async def chunk(
    upload_id: UUID,
    offset: Annotated[int, Path(ge=0, le=10485760)],
    request: Request,
    identity: Actor,
    x_content_sha256: Annotated[str, Header(pattern=r"^[a-f0-9]{64}$")],
):
    content = await request.body()
    return await run_in_threadpool(
        reply,
        request,
        lambda: service(request).chunk(identity, upload_id, offset, content, x_content_sha256),
    )


@router.post("/uploads/{upload_id}/complete", response_model=m.Envelope[m.UploadStatus])
def complete(upload_id: UUID, request: Request, identity: Actor):
    return reply(
        request,
        lambda: service(request).complete_upload(identity, upload_id, request.state.correlation_id),
    )


@router.post("/submissions", response_model=m.Envelope[m.Receipt])
def submit(body: m.Submission, request: Request, identity: Actor):
    return reply(
        request, lambda: service(request).submit(identity, body, request.state.correlation_id)
    )


@router.get("/operations/{operation_id}", response_model=m.Envelope[m.Receipt | None])
def receipt(operation_id: UUID, request: Request, identity: Actor):
    return reply(
        request,
        lambda: service(request).execute(identity, "RECEIPT", {"operationId": str(operation_id)}),
    )


class DeltaRequest(m.GrantRequest):
    cursor: UUID | None = None


class DeltaChange(BaseModel):
    sequence: m.PositiveText
    kind: str
    receipt: m.Receipt | None


class Delta(BaseModel):
    cursor: UUID
    snapshotRequired: bool
    hasMore: bool
    sequence: m.IntegerText
    changes: list[DeltaChange]
    submittedVersionId: UUID | None
    acceptedVersionId: UUID | None
    state: str


@router.post("/surveys/{survey_id}/changes", response_model=m.Envelope[Delta])
def changes(survey_id: UUID, body: DeltaRequest, request: Request, identity: Actor):
    return reply(
        request,
        lambda: service(request).execute(
            identity, "DELTA", {"surveyId": str(survey_id), **body.model_dump(mode="json")}
        ),
    )
