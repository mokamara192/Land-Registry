"""PR2-M3 GIS QA workspace, parcel status history and controlled GeoJSON export.

Read-only. Workspace and history use the PR1 parcel-read guard (jurisdiction of the
addressed parcel); export additionally needs the `gis:export` grant. Neighbours and
overlaps are filtered to the caller's jurisdiction inside SQL.
"""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.routers.m3_views import case_view, proposal_summary
from app.authz.guards import permission_guard
from app.core.config import Settings, get_settings
from app.core.security import Principal
from app.db.session import get_session
from app.repositories import gis_workspace as repo
from app.schemas.m3 import (
    GeometryVersionResponse,
    NearbyParcelResponse,
    OverlayResponse,
    StatusHistoryListResponse,
    StatusHistoryResponse,
    WorkspaceResponse,
)
from app.services import gis_workspace as service
from app.services.authorization import Capability
from app.services.cadastre import PARCEL_READ_CAPABILITIES

router = APIRouter(prefix="/api/v1/parcels", tags=["gis-workspace"])

SessionDependency = Annotated[AsyncSession, Depends(get_session)]
SettingsDependency = Annotated[Settings, Depends(get_settings)]

WorkspaceReader = Annotated[
    Principal,
    Depends(permission_guard("GIS_WORKSPACE_VIEWED", "PARCEL", *PARCEL_READ_CAPABILITIES)),
]
Exporter = Annotated[
    Principal, Depends(permission_guard("GIS_EXPORTED", "PARCEL", Capability.GIS_EXPORT))
]

_RESPONSES: dict[int | str, dict[str, str]] = {
    401: {"description": "Not authenticated."},
    403: {"description": "Permission missing or outside jurisdiction."},
    404: {"description": "No such parcel."},
}


def _status(r: repo.StatusHistoryRow) -> StatusHistoryResponse:
    return StatusHistoryResponse(
        fromStatus=r.from_status,
        toStatus=r.to_status,
        effectiveAt=r.effective_at,
        recordedAt=r.recorded_at,
        actorSubject=r.actor_subject,
        origin=r.origin,
        note=r.note,
    )


@router.get(
    "/{parcel_id}/gis-workspace",
    response_model=WorkspaceResponse,
    summary="GIS QA workspace: boundary history and hashes, neighbours, overlays, proposals",
    responses=_RESPONSES,
)
async def gis_workspace(
    parcel_id: UUID,
    principal: WorkspaceReader,
    session: SessionDependency,
    settings: SettingsDependency,
) -> WorkspaceResponse:
    w = await service.workspace(session, settings, principal, parcel_id)
    p = w.parcel
    return WorkspaceResponse(
        parcelId=p.id,
        parcelRef=p.parcel_ref,
        districtCode=p.district_code,
        status=p.status,
        ledgerStatus=p.ledger_status,
        geometry=p.geometry,
        areaSqm=float(p.area_sqm),
        perimeterM=float(p.perimeter_m),
        measurementSrid=p.measurement_srid,
        liveGeometrySha256=w.live_geometry_sha256,
        boundaryHistory=[
            GeometryVersionResponse(
                versionNo=v.version_no,
                recordedAt=v.recorded_at,
                areaSqm=float(v.area_sqm),
                perimeterM=float(v.perimeter_m),
                measurementSrid=v.measurement_srid,
                sourceSurveyId=v.source_survey_id,
                geometrySha256=v.geometry_sha256,
                geometry=v.geometry,
            )
            for v in w.history
        ],
        statusHistory=[_status(s) for s in w.status_history],
        nearby=[
            NearbyParcelResponse(
                parcelId=n.id,
                parcelRef=n.parcel_ref,
                status=n.status,
                relationship=n.relationship,  # type: ignore[arg-type]
                geometry=n.geometry,
            )
            for n in w.nearby
        ],
        overlaps=[n.parcel_ref for n in w.nearby if n.relationship == "OVERLAP"],
        restrictedOverlay=(
            OverlayResponse(
                available=True,
                label=w.restriction_overlay["label"],
                active=w.restriction_overlay["active"],
                activeRestrictions=w.restriction_overlay["activeRestrictions"],
                enforced=False,
            )
            if w.restriction_overlay is not None
            else None
        ),
        disputedOverlay=OverlayResponse(available=False, label=w.disputed_overlay["label"]),
        resurveyCases=[case_view(c) for c in w.cases],
        proposals=[proposal_summary(b) for b in w.proposals],
        exportAllowed=w.export_allowed,
    )


@router.get(
    "/{parcel_id}/status-history",
    response_model=StatusHistoryListResponse,
    summary="Append-only parcel status history",
    responses=_RESPONSES,
)
async def status_history(
    parcel_id: UUID, principal: WorkspaceReader, session: SessionDependency
) -> StatusHistoryListResponse:
    del principal
    rows = await service.status_history(session, parcel_id)
    return StatusHistoryListResponse(parcelId=parcel_id, items=[_status(r) for r in rows])


@router.get(
    "/{parcel_id}/gis-export",
    summary="Controlled GeoJSON export of the parcel workspace (gis:export grant; audited)",
    responses=_RESPONSES,
)
async def gis_export(
    parcel_id: UUID, principal: Exporter, session: SessionDependency
) -> dict[str, Any]:
    return await service.export(session, principal, parcel_id)
