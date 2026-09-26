"""Identity-only commands; registry legal workflows remain closed."""

import json
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.contracts import ERROR_RESPONSES
from app.core.errors import ServiceError, unavailable
from app.infrastructure.database import sign_context
from app.modules.identity.routes import authenticated
from app.modules.identity.tokens import Identity

router = APIRouter(prefix="/api/v1", tags=["identity administration"], responses=ERROR_RESPONSES)


class ChangeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operationId: UUID
    action: Literal["PROVISION_USER", "GRANT_ROLE", "REVOKE_GRANT", "DISABLE_USER", "ENABLE_USER"]
    targetId: UUID
    payload: dict = Field(description="Closed action-specific fields; see Phase 6 API contracts.")
    policyVersionId: UUID
    manifestId: UUID


class ChangeResult(BaseModel):
    success: Literal[True]
    data: dict
    correlationId: UUID


def execute(request: Request, identity: Identity, statement: str, parameters: dict):
    database = request.app.state.database
    try:
        with database.engine.begin() as connection:
            payload, mac = sign_context(connection, identity, database.key_id, database.key)
            connection.execute(
                text("SELECT foundation.bind_context(:p,:m)"), dict(p=payload, m=mac)
            )
            return connection.execute(text(statement), parameters).scalar_one()
    except DBAPIError as error:
        code = getattr(error.orig, "sqlstate", None)
        if code in {"28000", "42501"}:
            raise ServiceError(
                403, "ACCESS_DENIED", "Current authority and fresh MFA are required."
            ) from error
        if code in {"23505", "40001", "40P01"}:
            raise ServiceError(
                409, "ACCESS_CHANGE_CONFLICT", "The change conflicts with current state."
            ) from error
        if code in {"23514", "23503", "23502", "22023", "22P02", "22007", "22008", "22003"}:
            raise ServiceError(422, "INVALID_CHANGE", "The access change is invalid.") from error
        raise unavailable() from error


@router.get("/auth/grants", response_model=ChangeResult)
def grants(request: Request, identity: Annotated[Identity, Depends(authenticated)]):
    values = execute(request, identity, "SELECT iam.identity_capabilities()", {})
    return dict(success=True, data={"grants": values}, correlationId=request.state.correlation_id)


@router.post("/identity/change-requests", response_model=ChangeResult, status_code=201)
def request_change(
    body: ChangeRequest, request: Request, identity: Annotated[Identity, Depends(authenticated)]
):
    values = execute(
        request,
        identity,
        "SELECT iam.identity_request_change(:operation,:action,:target,"
        "CAST(:payload AS jsonb),:policy,:manifest,:correlation)",
        dict(
            operation=body.operationId,
            action=body.action,
            target=body.targetId,
            payload=json.dumps(body.payload),
            policy=body.policyVersionId,
            manifest=body.manifestId,
            correlation=UUID(request.state.correlation_id),
        ),
    )
    return dict(success=True, data=values, correlationId=request.state.correlation_id)


@router.post("/identity/change-requests/{operation}/approve", response_model=ChangeResult)
def approve(
    operation: UUID, request: Request, identity: Annotated[Identity, Depends(authenticated)]
):
    values = execute(
        request,
        identity,
        "SELECT iam.identity_approve_change(:operation,:correlation)",
        dict(operation=operation, correlation=UUID(request.state.correlation_id)),
    )
    return dict(success=True, data=values, correlationId=request.state.correlation_id)


@router.get("/identity/change-requests/{operation}", response_model=ChangeResult)
def review(
    operation: UUID, request: Request, identity: Annotated[Identity, Depends(authenticated)]
):
    values = execute(
        request,
        identity,
        "SELECT iam.identity_review_change(:operation)",
        dict(operation=operation),
    )
    return dict(success=True, data=values, correlationId=request.state.correlation_id)
