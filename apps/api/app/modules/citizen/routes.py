"""Private citizen projections; tokens are introspected before database locks."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, Request

from app.core.contracts import ERROR_RESPONSES
from app.modules.citizen import models
from app.modules.citizen.service import execute
from app.modules.identity.routes import authenticated
from app.modules.identity.tokens import Identity
from app.modules.registration.models import CasePage, Envelope

router = APIRouter(prefix="/api/v1/citizen", tags=["citizen"], responses=ERROR_RESPONSES)
Actor = Annotated[Identity, Depends(authenticated)]


def query(request, identity, statement, **parameters):
    data = execute(request.app.state.database, identity, statement, parameters)
    return dict(success=True, data=data, correlationId=request.state.correlation_id)


@router.get("/applications", response_model=Envelope[CasePage])
def applications(
    request: Request,
    identity: Actor,
    cursor: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 25,
):
    return query(
        request, identity, "SELECT citizen.applications(:cursor,:size)", cursor=cursor, size=limit
    )


@router.get("/properties", response_model=Envelope[models.PropertyPage])
def properties(
    request: Request,
    identity: Actor,
    cursor: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 25,
):
    return query(
        request, identity, "SELECT citizen.properties(:cursor,:size)", cursor=cursor, size=limit
    )


@router.get("/certificates", response_model=Envelope[models.CertificatePage])
def certificates(
    request: Request,
    identity: Actor,
    cursor: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 25,
):
    return query(
        request, identity, "SELECT citizen.certificates(:cursor,:size)", cursor=cursor, size=limit
    )


@router.get("/notifications", response_model=Envelope[models.NotificationPage])
def notifications(
    request: Request,
    identity: Actor,
    cursor: models.NotificationCursor | None = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 25,
):
    after_at = after_id = None
    if cursor is not None:
        after_at = datetime.fromisoformat(cursor[:27])
        after_id = UUID(cursor[28:])
    return query(
        request,
        identity,
        "SELECT citizen.notifications(:after_at,:after_id,:size)",
        after_at=after_at,
        after_id=after_id,
        size=limit,
    )


@router.get("/verify/{reference}", response_model=Envelope[models.VerificationResult])
def verify(request: Request, identity: Actor, reference: Annotated[UUID, Path()]):
    return query(
        request,
        identity,
        "SELECT citizen.verify(:reference,:correlation)",
        reference=reference,
        correlation=UUID(request.state.correlation_id),
    )
