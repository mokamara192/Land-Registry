"""Bound SQL for PR1-M7 anchoring (registration_anchors, blockchain_transactions).

No authorisation and no ledger calls live here. State transitions are enforced
again by the database guards in migration 0010; this module only issues them.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.blockchain.canonical import InterestFacts, RegistrationFacts


@dataclass(frozen=True, slots=True)
class AnchorRow:
    id: UUID
    anchor_key: str
    anchor_schema: str
    event_type: str
    parcel_id: UUID
    parcel_ref: str
    registration_decision_id: UUID
    registration_application_id: UUID
    ownership_state_ref: str
    canonical_payload: str
    ownership_state_canonical: str
    payload_sha256: str
    geometry_sha256: str
    ownership_state_sha256: str
    ledger_input: str
    channel_name: str
    chaincode_name: str
    chaincode_function: str
    status: str
    attempt_count: int
    next_attempt_at: datetime
    locked_until: datetime | None
    locked_by: str | None
    fabric_tx_id: str | None
    block_number: int | None
    ledger_tx_timestamp: str | None
    submitted_at: datetime | None
    confirmed_at: datetime | None
    last_error_class: str | None
    last_error_detail: str | None
    last_error_at: datetime | None
    correlation_id: str | None
    requested_by_subject: str
    created_at: datetime
    updated_at: datetime
    version: int

    @property
    def ledger_input_dict(self) -> dict[str, str]:
        return json.loads(self.ledger_input)


@dataclass(frozen=True, slots=True)
class AttemptRow:
    id: UUID
    attempt_no: int
    operation: str
    worker_id: str
    started_at: datetime
    finished_at: datetime | None
    outcome: str | None
    fabric_tx_id: str | None
    block_number: int | None
    validation_code: str | None
    error_class: str | None
    error_submitted: str | None
    error_detail: str | None


@dataclass(frozen=True, slots=True)
class RegisteredParcelRef:
    parcel_id: UUID
    parcel_ref: str
    status: str
    ledger_status: str
    registered_at: datetime | None
    registration_application_id: UUID | None
    applicant_subject: str | None


_ANCHOR_SELECT = """
SELECT a.id, a.anchor_key, a.anchor_schema, a.event_type, a.parcel_id, p.parcel_ref,
       a.registration_decision_id, a.registration_application_id, a.ownership_state_ref,
       a.canonical_payload, a.ownership_state_canonical, a.payload_sha256, a.geometry_sha256,
       a.ownership_state_sha256, a.ledger_input, a.channel_name, a.chaincode_name,
       a.chaincode_function, a.status, a.attempt_count, a.next_attempt_at, a.locked_until,
       a.locked_by, a.fabric_tx_id, a.block_number, a.ledger_tx_timestamp, a.submitted_at,
       a.confirmed_at, a.last_error_class, a.last_error_detail, a.last_error_at,
       a.correlation_id, a.requested_by_subject, a.created_at, a.updated_at, a.version
  FROM registration_anchors a
  JOIN parcels p ON p.id = a.parcel_id
"""


def _anchor(r: Any) -> AnchorRow:
    return AnchorRow(
        id=r.id,
        anchor_key=r.anchor_key,
        anchor_schema=r.anchor_schema,
        event_type=r.event_type,
        parcel_id=r.parcel_id,
        parcel_ref=r.parcel_ref,
        registration_decision_id=r.registration_decision_id,
        registration_application_id=r.registration_application_id,
        ownership_state_ref=r.ownership_state_ref,
        canonical_payload=r.canonical_payload,
        ownership_state_canonical=r.ownership_state_canonical,
        payload_sha256=r.payload_sha256,
        geometry_sha256=r.geometry_sha256,
        ownership_state_sha256=r.ownership_state_sha256,
        ledger_input=r.ledger_input,
        channel_name=r.channel_name,
        chaincode_name=r.chaincode_name,
        chaincode_function=r.chaincode_function,
        status=r.status,
        attempt_count=r.attempt_count,
        next_attempt_at=r.next_attempt_at,
        locked_until=r.locked_until,
        locked_by=r.locked_by,
        fabric_tx_id=r.fabric_tx_id,
        block_number=r.block_number,
        ledger_tx_timestamp=r.ledger_tx_timestamp,
        submitted_at=r.submitted_at,
        confirmed_at=r.confirmed_at,
        last_error_class=r.last_error_class,
        last_error_detail=r.last_error_detail,
        last_error_at=r.last_error_at,
        correlation_id=r.correlation_id,
        requested_by_subject=r.requested_by_subject,
        created_at=r.created_at,
        updated_at=r.updated_at,
        version=r.version,
    )


# ---------------------------------------------------------------------------
# Registration facts (authoritative state the snapshot is built from)
# ---------------------------------------------------------------------------
async def registered_parcel(session: AsyncSession, parcel_id: UUID) -> RegisteredParcelRef | None:
    r = (
        await session.execute(
            text(
                """
                SELECT p.id, p.parcel_ref, p.status, p.ledger_status, p.registered_at,
                       p.registration_application_id, a.applicant_subject
                  FROM parcels p
                  LEFT JOIN registration_applications a ON a.id = p.registration_application_id
                 WHERE p.id = CAST(:parcel AS uuid)
                """
            ),
            {"parcel": str(parcel_id)},
        )
    ).one_or_none()
    if r is None:
        return None
    return RegisteredParcelRef(
        parcel_id=r.id,
        parcel_ref=r.parcel_ref,
        status=r.status,
        ledger_status=r.ledger_status,
        registered_at=r.registered_at,
        registration_application_id=r.registration_application_id,
        applicant_subject=r.applicant_subject,
    )


async def registration_facts(session: AsyncSession, parcel_id: UUID) -> RegistrationFacts | None:
    """Read the live registration state of a parcel, or None if not registered.

    The geometry commitment is computed by PostGIS from the stored geometry so
    no client or Python geometry library is involved.
    """
    r = (
        await session.execute(
            text(
                """
                SELECT p.id, p.parcel_ref, d.code AS district_code, p.area_sqm, p.perimeter_m,
                       p.measurement_srid, p.land_use, p.tenure_type, p.registered_at,
                       p.source_survey_id, rd.id AS decision_id, rd.application_id,
                       rd.survey_review_id,
                       encode(sha256(ST_AsEWKB(p.geometry, 'NDR')), 'hex') AS geometry_sha256
                  FROM parcels p
                  JOIN districts d ON d.id = p.district_id
                  JOIN registration_decisions rd
                    ON rd.parcel_id = p.id AND rd.decision = 'APPROVED'
                 WHERE p.id = CAST(:parcel AS uuid)
                   AND p.status = 'REGISTERED' AND p.registered_at IS NOT NULL
                """
            ),
            {"parcel": str(parcel_id)},
        )
    ).one_or_none()
    if r is None:
        return None
    interests = await session.execute(
        text(
            """
            SELECT oi.id, oi.interest_type,
                   CASE WHEN oi.person_id IS NOT NULL THEN 'PERSON' ELSE 'INSTITUTION' END
                       AS party_type,
                   COALESCE(oi.person_id, oi.institution_id) AS party_id,
                   oi.share_numerator, oi.share_denominator, oi.source_event, oi.start_date
              FROM ownership_interests oi
             WHERE oi.parcel_id = CAST(:parcel AS uuid)
               AND oi.registration_decision_id = CAST(:decision AS uuid)
             ORDER BY oi.id
            """
        ),
        {"parcel": str(parcel_id), "decision": str(r.decision_id)},
    )
    return RegistrationFacts(
        parcel_id=r.id,
        parcel_ref=r.parcel_ref,
        district_code=r.district_code,
        area_sqm=r.area_sqm,
        perimeter_m=r.perimeter_m,
        measurement_srid=r.measurement_srid,
        land_use=r.land_use,
        tenure_type=r.tenure_type,
        registered_at=r.registered_at,
        registration_decision_id=r.decision_id,
        registration_application_id=r.application_id,
        source_survey_id=r.source_survey_id,
        survey_review_id=r.survey_review_id,
        geometry_sha256=r.geometry_sha256,
        interests=tuple(
            InterestFacts(
                interest_id=i.id,
                interest_type=i.interest_type,
                party_type=i.party_type,
                party_id=i.party_id,
                share_numerator=i.share_numerator,
                share_denominator=i.share_denominator,
                source_event=i.source_event,
                start_date=i.start_date,
            )
            for i in interests
        ),
    )


async def discover_unanchored(session: AsyncSession, limit: int = 20) -> list[UUID]:
    """REGISTERED parcels with an approved decision and no anchoring snapshot yet."""
    rows = await session.execute(
        text(
            """
            SELECT p.id
              FROM parcels p
              JOIN registration_decisions rd ON rd.parcel_id = p.id AND rd.decision = 'APPROVED'
             WHERE p.status = 'REGISTERED' AND p.ledger_status = 'NOT_ANCHORED'
               AND NOT EXISTS (SELECT 1 FROM registration_anchors a WHERE a.parcel_id = p.id)
             ORDER BY p.registered_at, p.id
             LIMIT :limit
            """
        ),
        {"limit": limit},
    )
    return [r.id for r in rows]


# ---------------------------------------------------------------------------
# Anchor records
# ---------------------------------------------------------------------------
async def find_anchor_for_parcel(
    session: AsyncSession, parcel_id: UUID, *, for_update: bool = False
) -> AnchorRow | None:
    sql = _ANCHOR_SELECT + (
        " WHERE a.parcel_id = CAST(:parcel AS uuid) AND a.event_type = 'INITIAL_REGISTRATION'"
    )
    if for_update:
        sql += " FOR UPDATE OF a"
    r = (await session.execute(text(sql), {"parcel": str(parcel_id)})).one_or_none()
    return _anchor(r) if r else None


async def get_anchor(session: AsyncSession, anchor_id: UUID) -> AnchorRow | None:
    r = (
        await session.execute(
            text(_ANCHOR_SELECT + " WHERE a.id = CAST(:id AS uuid)"), {"id": str(anchor_id)}
        )
    ).one_or_none()
    return _anchor(r) if r else None


async def insert_anchor(
    session: AsyncSession,
    *,
    anchor_key: str,
    anchor_schema: str,
    parcel_id: UUID,
    registration_decision_id: UUID,
    registration_application_id: UUID,
    ownership_state_ref: str,
    canonical_payload: str,
    ownership_state_canonical: str,
    payload_sha256: str,
    geometry_sha256: str,
    ownership_state_sha256: str,
    ledger_input: str,
    channel_name: str,
    chaincode_name: str,
    requested_by_subject: str,
    correlation_id: str | None,
) -> UUID | None:
    """Insert the immutable snapshot; None if one already exists (idempotent)."""
    return (
        await session.execute(
            text(
                """
                INSERT INTO registration_anchors
                    (anchor_key, anchor_schema, parcel_id, registration_decision_id,
                     registration_application_id, ownership_state_ref, canonical_payload,
                     ownership_state_canonical, payload_sha256, geometry_sha256,
                     ownership_state_sha256, ledger_input, channel_name, chaincode_name,
                     requested_by_subject, correlation_id)
                VALUES (:key, :schema, CAST(:parcel AS uuid), CAST(:decision AS uuid),
                        CAST(:app AS uuid), :osr, :payload, :ownership, :payload_sha,
                        :geometry_sha, :ownership_sha, :ledger_input, :channel, :chaincode,
                        :subject, :correlation)
                ON CONFLICT DO NOTHING
                RETURNING id
                """
            ),
            {
                "key": anchor_key,
                "schema": anchor_schema,
                "parcel": str(parcel_id),
                "decision": str(registration_decision_id),
                "app": str(registration_application_id),
                "osr": ownership_state_ref,
                "payload": canonical_payload,
                "ownership": ownership_state_canonical,
                "payload_sha": payload_sha256,
                "geometry_sha": geometry_sha256,
                "ownership_sha": ownership_state_sha256,
                "ledger_input": ledger_input,
                "channel": channel_name,
                "chaincode": chaincode_name,
                "subject": requested_by_subject,
                "correlation": correlation_id,
            },
        )
    ).scalar_one_or_none()


async def set_parcel_ledger_status(session: AsyncSession, parcel_id: UUID, status: str) -> None:
    await session.execute(
        text(
            "UPDATE parcels SET ledger_status = :status "
            "WHERE id = CAST(:parcel AS uuid) AND ledger_status IS DISTINCT FROM :status"
        ),
        {"parcel": str(parcel_id), "status": status},
    )


async def claim(
    session: AsyncSession,
    *,
    worker_id: str,
    lease_seconds: float,
    anchor_id: UUID | None = None,
) -> AnchorRow | None:
    """Lease the next due anchor (or a specific one) with FOR UPDATE SKIP LOCKED.

    Due means: PENDING or FAILED_RETRYABLE whose backoff has elapsed, or
    SUBMITTED whose lease has expired (a worker died mid-attempt: reconcile).
    An anchor leased by a live worker is never taken.
    """
    where = """
        ((a.status IN ('PENDING', 'FAILED_RETRYABLE') AND a.next_attempt_at <= clock_timestamp())
          OR a.status = 'SUBMITTED')
        AND (a.locked_until IS NULL OR a.locked_until < clock_timestamp())
    """
    params: dict[str, Any] = {"worker": worker_id, "lease": lease_seconds}
    if anchor_id is not None:
        where += " AND a.id = CAST(:id AS uuid)"
        params["id"] = str(anchor_id)
    claimed = (
        await session.execute(
            text(
                # `where` is assembled only from the constant fragments above;
                # every value travels as a bound parameter.
                f"""
                WITH next AS (
                    SELECT a.id FROM registration_anchors a
                     WHERE {where}
                     ORDER BY a.next_attempt_at, a.id
                     LIMIT 1
                     FOR UPDATE SKIP LOCKED
                )
                UPDATE registration_anchors a
                   SET locked_by = :worker,
                       locked_until = clock_timestamp() + make_interval(secs => :lease)
                  FROM next WHERE a.id = next.id
                RETURNING a.id
                """  # noqa: S608
            ),
            params,
        )
    ).scalar_one_or_none()
    if claimed is None:
        return None
    return await get_anchor(session, claimed)


async def update_anchor(
    session: AsyncSession, anchor_id: UUID, worker_id: str | None, **fields: Any
) -> bool:
    """Apply `fields`; when `worker_id` is given, only while that worker holds the lease."""
    allowed = {
        "status",
        "attempt_count",
        "next_attempt_at",
        "locked_until",
        "locked_by",
        "fabric_tx_id",
        "block_number",
        "ledger_tx_timestamp",
        "submitted_at",
        "confirmed_at",
        "last_error_class",
        "last_error_detail",
        "last_error_at",
        "correlation_id",
    }
    unknown = set(fields) - allowed
    if unknown:
        raise ValueError(f"not updatable: {sorted(unknown)}")
    assignments = ", ".join(f"{name} = :{name}" for name in fields)
    params = {**fields, "id": str(anchor_id)}
    # Column names come only from the allow-list above; values are bound parameters.
    sql = f"UPDATE registration_anchors SET {assignments} WHERE id = CAST(:id AS uuid)"  # noqa: S608
    if worker_id is not None:
        sql += " AND locked_by = :worker"
        params["worker"] = worker_id
    result = await session.execute(text(sql), params)
    return (result.rowcount or 0) == 1  # type: ignore[attr-defined]


# ---------------------------------------------------------------------------
# Attempt log
# ---------------------------------------------------------------------------
async def abandon_open_attempts(session: AsyncSession, anchor_id: UUID) -> int:
    """Close attempts a crashed worker never finished. Their outcome was never seen."""
    result = await session.execute(
        text(
            """
            UPDATE blockchain_transactions
               SET finished_at = clock_timestamp(), outcome = 'ABANDONED'
             WHERE anchor_id = CAST(:anchor AS uuid) AND finished_at IS NULL
            """
        ),
        {"anchor": str(anchor_id)},
    )
    return result.rowcount or 0  # type: ignore[attr-defined]


async def insert_attempt(
    session: AsyncSession,
    *,
    anchor: AnchorRow,
    attempt_no: int,
    operation: str,
    function: str,
    worker_id: str,
    correlation_id: str | None,
) -> UUID:
    return (
        await session.execute(
            text(
                """
                INSERT INTO blockchain_transactions
                    (anchor_id, attempt_no, operation, channel_name, chaincode_name,
                     chaincode_function, worker_id, correlation_id)
                VALUES (CAST(:anchor AS uuid), :attempt, :operation, :channel, :chaincode,
                        :function, :worker, :correlation)
                RETURNING id
                """
            ),
            {
                "anchor": str(anchor.id),
                "attempt": attempt_no,
                "operation": operation,
                "channel": anchor.channel_name,
                "chaincode": anchor.chaincode_name,
                "function": function,
                "worker": worker_id,
                "correlation": correlation_id,
            },
        )
    ).scalar_one()


async def finish_attempt(
    session: AsyncSession,
    attempt_id: UUID,
    *,
    outcome: str,
    fabric_tx_id: str | None = None,
    block_number: int | None = None,
    validation_code: str | None = None,
    error_class: str | None = None,
    error_submitted: str | None = None,
    error_detail: str | None = None,
) -> None:
    await session.execute(
        text(
            """
            UPDATE blockchain_transactions
               SET finished_at = clock_timestamp(), outcome = :outcome, fabric_tx_id = :tx,
                   block_number = :block, validation_code = :code, error_class = :error_class,
                   error_submitted = :submitted, error_detail = :detail
             WHERE id = CAST(:id AS uuid) AND finished_at IS NULL
            """
        ),
        {
            "id": str(attempt_id),
            "outcome": outcome,
            "tx": fabric_tx_id,
            "block": block_number,
            "code": validation_code,
            "error_class": error_class,
            "submitted": error_submitted,
            "detail": (error_detail or None) and error_detail[:500],
        },
    )


async def list_attempts(session: AsyncSession, anchor_id: UUID) -> list[AttemptRow]:
    rows = await session.execute(
        text(
            """
            SELECT id, attempt_no, operation, worker_id, started_at, finished_at, outcome,
                   fabric_tx_id, block_number, validation_code, error_class, error_submitted,
                   error_detail
              FROM blockchain_transactions
             WHERE anchor_id = CAST(:anchor AS uuid)
             ORDER BY started_at, attempt_no, operation
            """
        ),
        {"anchor": str(anchor_id)},
    )
    return [
        AttemptRow(
            id=r.id,
            attempt_no=r.attempt_no,
            operation=r.operation,
            worker_id=r.worker_id,
            started_at=r.started_at,
            finished_at=r.finished_at,
            outcome=r.outcome,
            fabric_tx_id=r.fabric_tx_id,
            block_number=r.block_number,
            validation_code=r.validation_code,
            error_class=r.error_class,
            error_submitted=r.error_submitted,
            error_detail=r.error_detail,
        )
        for r in rows
    ]


async def status_counts(session: AsyncSession) -> dict[str, int]:
    rows = await session.execute(
        text(
            """
            SELECT ledger_status, count(*) AS n FROM parcels
             WHERE status = 'REGISTERED' GROUP BY ledger_status
            """
        )
    )
    return {r.ledger_status: r.n for r in rows}


async def recent_anchors(session: AsyncSession, limit: int = 50) -> list[AnchorRow]:
    rows = await session.execute(
        text(_ANCHOR_SELECT + " ORDER BY a.updated_at DESC, a.id LIMIT :limit"), {"limit": limit}
    )
    return [_anchor(r) for r in rows]
