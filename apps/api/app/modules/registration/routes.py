"""Private versioned applications; tokens are introspected before database locks."""

import json
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, Request

from app.core.contracts import ERROR_RESPONSES
from app.modules.identity.routes import authenticated
from app.modules.identity.tokens import Identity
from app.modules.registration import models
from app.modules.registration.service import execute

router = APIRouter(prefix="/api/v1/applications", tags=["registration"], responses=ERROR_RESPONSES)
Actor = Annotated[Identity, Depends(authenticated)]


def query(request, identity, statement, **parameters):
    data = execute(request.app.state.database, identity, statement, parameters)
    return dict(success=True, data=data, correlationId=request.state.correlation_id)


def mutate(request, identity, action, case_id, body):
    payload = body.model_dump(
        mode="json", exclude={"action", "operationId", "manifestId", "caseId"}
    )
    return query(
        request,
        identity,
        "SELECT workflow.registration_mutate(:operation,:action,:target,CAST(:p AS jsonb),"
        ":manifest,:correlation)",
        operation=body.operationId,
        action=action,
        target=case_id,
        p=json.dumps(payload),
        manifest=body.manifestId,
        correlation=UUID(request.state.correlation_id),
    )


@router.post("", response_model=models.Envelope[models.Summary], status_code=201)
def create(body: models.CreateApplication, request: Request, identity: Actor):
    return mutate(request, identity, "CREATE", body.caseId, body)


@router.post("/{case_id}/commands", response_model=models.Envelope[models.Summary])
def command(case_id: UUID, body: models.Command, request: Request, identity: Actor):
    return mutate(request, identity, body.action, case_id, body)


@router.get("/{case_id}", response_model=models.Envelope[models.Detail])
def detail(case_id: UUID, request: Request, identity: Actor):
    return query(request, identity, "SELECT workflow.registration_get(:target)", target=case_id)


@router.get(
    "/{case_id}/versions/{revision}", response_model=models.Envelope[models.SubmissionVersion]
)
def version(
    case_id: UUID,
    revision: Annotated[int, Path(ge=1, le=2147483647)],
    request: Request,
    identity: Actor,
):
    return query(
        request,
        identity,
        "SELECT workflow.registration_version(:target,:revision)",
        target=case_id,
        revision=revision,
    )


@router.get("/{case_id}/history", response_model=models.Envelope[models.HistoryPage])
def history(
    case_id: UUID,
    request: Request,
    identity: Actor,
    afterVersion: Annotated[int, Query(ge=0, le=9223372036854775807)] = 0,
    limit: Annotated[int, Query(ge=1, le=50)] = 25,
):
    return query(
        request,
        identity,
        "SELECT workflow.registration_history(:target,:after,:size)",
        target=case_id,
        after=afterVersion,
        size=limit,
    )


@router.get("", response_model=models.Envelope[models.CasePage])
def search(
    request: Request,
    identity: Actor,
    jurisdictionId: UUID,
    cursor: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 25,
):
    return query(
        request,
        identity,
        "SELECT workflow.registration_search(:scope,:cursor,:size)",
        scope=jurisdictionId,
        cursor=cursor,
        size=limit,
    )
