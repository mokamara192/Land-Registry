"""PR2-M3 GIS QA workspace, parcel status history and controlled export (ADR-0022 C-5, C-6;
matrix §3.3 `gis:map_view` realised through the PR1 parcel-read permissions, `gis:export`).

* The workspace shows the authoritative parcel, its append-only boundary history with the
  anchor-algorithm hash of each version, the live geometry hash, its status history,
  neighbours and interior overlaps INSIDE THE CALLER'S JURISDICTION (filtered in SQL),
  resurvey cases and boundary-correction PROPOSALS (shown apart from history and labelled
  "Proposed — not applied").
* RESTRICTED overlay: only for callers holding `restriction:view` covering the parcel,
  labelled "Restriction recorded — not enforced by this prototype". It blocks nothing.
* DISPUTED overlay: not available until PR2-M5. No dispute state is inferred or invented.
* Everything here is read-only. Export is grant-only (`gis:export`), jurisdiction-checked,
  audited, and carries no dispute state, no owner or personal data.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.authz.context import Jurisdiction
from app.authz.resolver import ResourceKind, resolve_in_transaction
from app.core.config import Settings
from app.core.security import Principal
from app.repositories import boundary as boundary_repo
from app.repositories import cadastre as cadastre_repo
from app.repositories import gis_workspace as repo
from app.repositories import resurvey as resurvey_repo
from app.services import audit
from app.services.authorization import Capability
from app.services.boundary_corrections import PROPOSAL_LABEL
from app.services.cadastre import PARCEL_READ_CAPABILITIES
from app.services.m3_common import err

RESTRICTED_LABEL = "Restriction recorded — not enforced by this prototype"
DISPUTED_LABEL = "Dispute information not available (planned for PR2-M5)"
WORKSPACE_NOTICE = (
    "PROTOTYPE GIS workspace on synthetic data. The PostGIS record is authoritative; the map "
    "is illustrative. Boundary proposals are never applied in PR2-M3. Nothing here is a "
    "legal boundary determination (LEGAL VALIDATION REQUIRED)."
)
GEOMETRY_HASH_ALGORITHM = "SHA-256/EWKB-NDR/SRID4326"


@dataclass(frozen=True, slots=True)
class Workspace:
    parcel: cadastre_repo.ParcelRow
    live_geometry_sha256: str
    history: list[repo.GeometryVersionRow]
    status_history: list[repo.StatusHistoryRow]
    nearby: list[repo.NearbyRow]
    restriction_overlay: dict[str, Any] | None
    disputed_overlay: dict[str, Any]
    cases: list[resurvey_repo.CaseRow]
    proposals: list[boundary_repo.ProposalRow]
    export_allowed: bool


async def _parcel(
    session: AsyncSession, parcel_id: UUID
) -> tuple[cadastre_repo.ParcelRow, Jurisdiction]:
    parcel = await cadastre_repo.get_parcel(session, parcel_id)
    if parcel is None:
        raise err("parcel_not_found", "The parcel was not found.", 404)
    where = await resolve_in_transaction(session, ResourceKind.PARCEL, parcel_id)
    assert where is not None
    return parcel, where


async def workspace(
    session: AsyncSession, settings: Settings, principal: Principal, parcel_id: UUID
) -> Workspace:
    del settings  # measurement settings are already applied by the stored data
    scope = principal.authz.scope_for(*PARCEL_READ_CAPABILITIES)
    async with session.begin():
        parcel, where = await _parcel(session, parcel_id)
        restriction_overlay = None
        if principal.authz.covers(Capability.RESTRICTION_VIEW, where):
            count = await repo.active_restriction_count(session, parcel_id)
            restriction_overlay = {
                "active": count > 0,
                "activeRestrictions": count,
                "label": RESTRICTED_LABEL,
                "enforced": False,
            }
        cases, _ = await resurvey_repo.list_cases(
            session, scope, status=None, parcel_id=parcel_id, limit=20, offset=0
        )
        proposals, _ = await boundary_repo.list_proposals(
            session, scope, status=None, parcel_id=parcel_id, case_id=None, limit=20, offset=0
        )
        live = await repo.live_geometry_sha256(session, parcel_id)
        assert live is not None
        return Workspace(
            parcel=parcel,
            live_geometry_sha256=live,
            history=await repo.geometry_history(session, parcel_id),
            status_history=await repo.status_history(session, parcel_id),
            nearby=await repo.nearby_parcels(session, parcel_id, scope),
            restriction_overlay=restriction_overlay,
            disputed_overlay={"available": False, "label": DISPUTED_LABEL},
            cases=cases,
            proposals=proposals,
            export_allowed=principal.authz.covers(Capability.GIS_EXPORT, where),
        )


async def status_history(session: AsyncSession, parcel_id: UUID) -> list[repo.StatusHistoryRow]:
    async with session.begin():
        await _parcel(session, parcel_id)
        return await repo.status_history(session, parcel_id)


def _feature(geometry: dict[str, Any], properties: dict[str, Any]) -> dict[str, Any]:
    return {"type": "Feature", "geometry": geometry, "properties": properties}


async def export(session: AsyncSession, principal: Principal, parcel_id: UUID) -> dict[str, Any]:
    """A GeoJSON FeatureCollection of the parcel workspace (grant-only, audited).

    Contains spatial facts and references only: no owner, contact or document data and
    no dispute state. A restriction flag appears only for `restriction:view` holders.
    """
    scope = principal.authz.scope_for(*PARCEL_READ_CAPABILITIES)
    async with session.begin():
        parcel, where = await _parcel(session, parcel_id)
        if not principal.authz.covers(Capability.GIS_EXPORT, where):
            raise err("outside_jurisdiction", "This record is outside your jurisdiction.", 403)
        history = await repo.geometry_history(session, parcel_id)
        nearby = await repo.nearby_parcels(session, parcel_id, scope)
        proposals, _ = await boundary_repo.list_proposals(
            session, scope, status=None, parcel_id=parcel_id, case_id=None, limit=20, offset=0
        )
        live = await repo.live_geometry_sha256(session, parcel_id)
        current: dict[str, Any] = {
            "layer": "AUTHORITATIVE_PARCEL",
            "parcelRef": parcel.parcel_ref,
            "status": parcel.status,
            "areaSqm": float(parcel.area_sqm),
            "perimeterM": float(parcel.perimeter_m),
            "measurementSrid": parcel.measurement_srid,
            "geometrySha256": live,
            "geometryHashAlgorithm": GEOMETRY_HASH_ALGORITHM,
        }
        if principal.authz.covers(Capability.RESTRICTION_VIEW, where):
            count = await repo.active_restriction_count(session, parcel_id)
            current["restrictionRecorded"] = count > 0
            current["restrictionLabel"] = RESTRICTED_LABEL
        features = [_feature(parcel.geometry, current)]
        features += [
            _feature(
                v.geometry,
                {
                    "layer": "BOUNDARY_HISTORY",
                    "parcelRef": parcel.parcel_ref,
                    "versionNo": v.version_no,
                    "recordedAt": v.recorded_at.isoformat(),
                    "geometrySha256": v.geometry_sha256,
                },
            )
            for v in history
        ]
        features += [
            _feature(
                n.geometry,
                {"layer": "NEIGHBOUR", "parcelRef": n.parcel_ref, "relationship": n.relationship},
            )
            for n in nearby
        ]
        features += [
            _feature(
                p.proposed_geometry,
                {
                    "layer": "BOUNDARY_PROPOSAL",
                    "proposalRef": p.proposal_ref,
                    "status": p.status,
                    "label": PROPOSAL_LABEL,
                    "applied": False,
                    "geometrySha256": p.proposed_geometry_sha256,
                },
            )
            for p in proposals
        ]
        await audit.record(
            session,
            principal,
            "GIS_EXPORTED",
            "SUCCESS",
            "PARCEL",
            parcel_id,
            None,
            {
                "parcelRef": parcel.parcel_ref,
                "features": len(features),
                "neighbours": len(nearby),
                "proposals": len(proposals),
            },
            permission=Capability.GIS_EXPORT.value,
            district_id=where.district_id,
        )
    return {
        "type": "FeatureCollection",
        "crs": {"type": "name", "properties": {"name": "EPSG:4326"}},
        "notice": WORKSPACE_NOTICE,
        "disputedOverlay": DISPUTED_LABEL,
        "features": features,
    }
