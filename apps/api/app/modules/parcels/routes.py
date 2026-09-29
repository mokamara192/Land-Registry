"""Private parcel preparation, bounded map/search and indicative spatial analysis."""

import json
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, Request

from app.core.contracts import ERROR_RESPONSES
from app.modules.identity.routes import authenticated
from app.modules.identity.tokens import Identity
from app.modules.parcels.models import AnalyzeGeometry, Command, CreateParcel, Result, WriteParcel
from app.modules.parcels.service import execute

router = APIRouter(prefix="/api/v1", tags=["parcels and GIS"], responses=ERROR_RESPONSES)
Actor = Annotated[Identity, Depends(authenticated)]


def query(request, identity, statement, **parameters):
    result = execute(request.app.state.database, identity, statement, parameters)
    return dict(success=True, data=result, correlationId=request.state.correlation_id)


def mutate(request, identity, action, parcel_id, body):
    payload = body.model_dump(
        mode="json", exclude={"operationId", "policyVersionId", "manifestId", "parcelId"}
    )
    return query(
        request,
        identity,
        "SELECT gis.parcel_mutate(:operation,:action,:target,CAST(:payload AS jsonb),"
        ":policy,:manifest,:correlation)",
        operation=body.operationId,
        action=action,
        target=parcel_id,
        payload=json.dumps(payload),
        policy=body.policyVersionId,
        manifest=body.manifestId,
        correlation=UUID(request.state.correlation_id),
    )


@router.post("/parcels", response_model=Result, status_code=201)
def create(body: CreateParcel, request: Request, identity: Actor):
    return mutate(request, identity, "CREATE", body.parcelId, body)


@router.put("/parcels/{parcel_id}", response_model=Result)
def update(parcel_id: UUID, body: WriteParcel, request: Request, identity: Actor):
    return mutate(request, identity, "UPDATE", parcel_id, body)


@router.delete("/parcels/{parcel_id}", response_model=Result)
def retire(parcel_id: UUID, body: Command, request: Request, identity: Actor):
    """Retire an unlinked provisional parcel and preserve every draft version."""
    return mutate(request, identity, "RETIRE", parcel_id, body)


@router.get("/parcels/{parcel_id}", response_model=Result)
def detail(parcel_id: UUID, request: Request, identity: Actor):
    return query(request, identity, "SELECT gis.parcel_get(:target,NULL)", target=parcel_id)


@router.get("/parcels/{parcel_id}/versions/{revision}", response_model=Result)
def version(
    parcel_id: UUID,
    revision: Annotated[int, Path(ge=1, le=9223372036854775807)],
    request: Request,
    identity: Actor,
):
    return query(
        request,
        identity,
        "SELECT gis.parcel_get(:target,:revision)",
        target=parcel_id,
        revision=revision,
    )


@router.get("/parcels/{parcel_id}/history", response_model=Result)
def history(
    parcel_id: UUID,
    request: Request,
    identity: Actor,
    afterRevision: Annotated[int, Query(ge=0, le=9223372036854775807)] = 0,
    limit: Annotated[int, Query(ge=1, le=50)] = 25,
):
    return query(
        request,
        identity,
        "SELECT gis.parcel_history(:target,:after,:size)",
        target=parcel_id,
        after=afterRevision,
        size=limit,
    )


@router.get("/parcels", response_model=Result)
def search(
    request: Request,
    identity: Actor,
    jurisdictionId: UUID,
    state: Literal["PROVISIONAL", "REGISTERED", "RETIRED", "INCIDENT_HELD"] | None = None,
    officialNumber: Annotated[str | None, Query(max_length=64)] = None,
    cursor: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
):
    return query(
        request,
        identity,
        "SELECT gis.parcel_search(:jurisdiction,:state,:official,:after,:size)",
        jurisdiction=jurisdictionId,
        state=state,
        official=officialNumber,
        after=cursor,
        size=limit,
    )


@router.post("/gis/geometry/analyze", response_model=Result)
def analyze(body: AnalyzeGeometry, request: Request, identity: Actor):
    return query(
        request,
        identity,
        "SELECT gis.parcel_analyze(:jurisdiction,CAST(:geometry AS jsonb),"
        "CAST(:comparison AS jsonb))",
        jurisdiction=body.jurisdictionId,
        geometry=body.geometry.model_dump_json(),
        comparison=body.comparison.model_dump_json() if body.comparison else None,
    )


@router.get("/maps/parcels", response_model=Result)
def map_parcels(
    request: Request,
    identity: Actor,
    jurisdictionId: UUID,
    west: Annotated[float, Query(ge=-180, le=180, allow_inf_nan=False)],
    south: Annotated[float, Query(ge=-85, le=85, allow_inf_nan=False)],
    east: Annotated[float, Query(ge=-180, le=180, allow_inf_nan=False)],
    north: Annotated[float, Query(ge=-85, le=85, allow_inf_nan=False)],
    cursor: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 25,
):
    return query(
        request,
        identity,
        "SELECT gis.parcel_map(:jurisdiction,:west,:south,:east,:north,:after,:size)",
        jurisdiction=jurisdictionId,
        west=west,
        south=south,
        east=east,
        north=north,
        after=cursor,
        size=limit,
    )
