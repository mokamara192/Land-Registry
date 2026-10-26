"""Bound SQL for PR1-M9 ownership transfers.

No authorisation and no ledger calls live here. Every state change is enforced
again by the guard triggers of migration 0012; this module only issues it.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.authz.context import ScopeSet, scope_sql

ACTIVE_STATUSES = ("SUBMITTED", "UNDER_REVIEW")


# ---------------------------------------------------------------------------
# Rows
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class TransferRow:
    id: UUID
    transfer_ref: str
    parcel_id: UUID
    parcel_ref: str
    from_interest_id: UUID
    from_person_id: UUID
    from_display_name: str
    expected_ownership_state_ref: str
    to_person_id: UUID
    to_display_name: str
    to_recipient_ref: str
    to_ownership_state_ref: str
    interest_type: str
    share_numerator: int
    share_denominator: int
    notes: str | None
    request_canonical: str
    request_sha256: str
    requested_by_subject: str
    requested_at: datetime
    idempotency_key: str
    request_fingerprint: str
    status: str
    review_started_at: datetime | None
    review_started_by_subject: str | None
    cancelled_at: datetime | None
    cancelled_by_subject: str | None
    approved_at: datetime | None
    effective_date: date | None
    to_interest_id: UUID | None
    superseded_certificate_id: UUID | None
    rejected_at: datetime | None
    created_at: datetime
    updated_at: datetime
    version: int

    @property
    def request(self) -> dict[str, Any]:
        return json.loads(self.request_canonical)


@dataclass(frozen=True, slots=True)
class DecisionRow:
    id: UUID
    transfer_id: UUID
    decision: str
    transfer_version: int
    reason: str | None
    internal_note: str | None
    registration_check: str | None
    previous_transfer_check: str | None
    decided_by_subject: str
    decided_at: datetime
    idempotency_key: str
    request_sha256: str


@dataclass(frozen=True, slots=True)
class TransferEventRow:
    id: UUID
    event_type: str
    from_status: str | None
    to_status: str | None
    occurred_at: datetime
    actor_subject: str
    details: dict[str, Any]


@dataclass(frozen=True, slots=True)
class TransferAnchorRow:
    id: UUID
    transfer_id: UUID
    transfer_ref: str
    parcel_id: UUID
    anchor_key: str
    anchor_schema: str
    canonical_payload: str
    payload_sha256: str
    ownership_state_canonical: str
    ownership_state_sha256: str
    ledger_input: str
    ledger_input_sha256: str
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
    requested_by_subject: str
    created_at: datetime
    updated_at: datetime

    @property
    def ledger_input_dict(self) -> dict[str, str]:
        return json.loads(self.ledger_input)


@dataclass(frozen=True, slots=True)
class AttemptRow:
    attempt_no: int
    operation: str
    worker_id: str
    started_at: datetime
    finished_at: datetime | None
    outcome: str | None
    fabric_tx_id: str | None
    block_number: int | None
    error_class: str | None
    error_submitted: str | None


@dataclass(frozen=True, slots=True)
class InterestRow:
    id: UUID
    person_id: UUID | None
    institution_id: UUID | None
    party_type: str
    party_name: str
    interest_type: str
    share_numerator: int
    share_denominator: int
    start_date: date
    end_date: date | None
    is_current: bool
    source_event: str
    registration_decision_id: UUID | None
    transfer_id: UUID | None
    transfer_ref: str | None
    closed_by_transfer_id: UUID | None
    closed_by_transfer_ref: str | None
    end_reason: str | None
    created_at: datetime
    closed_at: datetime | None


@dataclass(frozen=True, slots=True)
class ParcelOwnership:
    """The authoritative ownership state of a parcel, read under the caller's transaction."""

    parcel_id: UUID
    parcel_ref: str
    parcel_status: str
    ledger_status: str
    district_code: str
    district_name: str
    community_name: str | None
    area_sqm: Decimal
    registered_at: datetime | None
    registration_decision_id: UUID | None
    registration_anchor_id: UUID | None
    registration_anchor_key: str | None
    registration_anchor_status: str | None
    registration_payload_sha256: str | None
    current: tuple[InterestRow, ...]

    @property
    def current_state_ref(self) -> str | None:
        """``osr:v1:<transfer>`` if the current interest came from a transfer, else the registration."""
        if len(self.current) != 1:
            return None
        interest = self.current[0]
        if interest.transfer_id is not None:
            return f"osr:v1:{interest.transfer_id}"
        if interest.registration_decision_id is not None:
            return f"osr:v1:{interest.registration_decision_id}"
        return None


@dataclass(frozen=True, slots=True)
class Profile:
    person_id: UUID
    keycloak_subject: str
    display_name: str
    recipient_ref: str


@dataclass(frozen=True, slots=True)
class HoldingRow:
    parcel_id: UUID
    parcel_ref: str
    district_name: str
    community_name: str | None
    area_sqm: Decimal
    ledger_status: str
    interest_id: UUID
    interest_type: str
    share_numerator: int
    share_denominator: int
    start_date: date
    source_event: str
    registration_decision_id: UUID | None
    transfer_id: UUID | None

    @property
    def ownership_state_ref(self) -> str | None:
        if self.transfer_id is not None:
            return f"osr:v1:{self.transfer_id}"
        if self.registration_decision_id is not None:
            return f"osr:v1:{self.registration_decision_id}"
        return None


_TRANSFER_SELECT = """
SELECT t.id, t.transfer_ref, t.parcel_id, p.parcel_ref, t.from_interest_id, t.from_person_id,
       fp.display_name AS from_display_name, t.expected_ownership_state_ref, t.to_person_id,
       tp.display_name AS to_display_name, t.to_recipient_ref, t.to_ownership_state_ref,
       t.interest_type, t.share_numerator, t.share_denominator, t.notes, t.request_canonical,
       t.request_sha256, t.requested_by_subject, t.requested_at, t.idempotency_key,
       t.request_fingerprint, t.status, t.review_started_at, t.review_started_by_subject,
       t.cancelled_at, t.cancelled_by_subject, t.approved_at, t.effective_date,
       t.to_interest_id, t.superseded_certificate_id, t.rejected_at, t.created_at,
       t.updated_at, t.version
  FROM ownership_transfers t
  JOIN parcels p ON p.id = t.parcel_id
  JOIN persons fp ON fp.id = t.from_person_id
  JOIN persons tp ON tp.id = t.to_person_id
"""

_ANCHOR_SELECT = """
SELECT a.id, a.transfer_id, t.transfer_ref, a.parcel_id, a.anchor_key, a.anchor_schema,
       a.canonical_payload, a.payload_sha256, a.ownership_state_canonical,
       a.ownership_state_sha256, a.ledger_input, a.ledger_input_sha256, a.channel_name,
       a.chaincode_name, a.chaincode_function, a.status, a.attempt_count, a.next_attempt_at,
       a.locked_until, a.locked_by, a.fabric_tx_id, a.block_number, a.ledger_tx_timestamp,
       a.submitted_at, a.confirmed_at, a.last_error_class, a.last_error_detail,
       a.last_error_at, a.requested_by_subject, a.created_at, a.updated_at
  FROM transfer_anchors a
  JOIN ownership_transfers t ON t.id = a.transfer_id
"""

_INTEREST_SELECT = """
SELECT oi.id, oi.person_id, oi.institution_id,
       CASE WHEN oi.person_id IS NOT NULL THEN 'PERSON' ELSE 'INSTITUTION' END AS party_type,
       COALESCE(pe.display_name, i.name) AS party_name, oi.interest_type, oi.share_numerator,
       oi.share_denominator, oi.start_date, oi.end_date, oi.is_current, oi.source_event,
       oi.registration_decision_id, oi.transfer_id, st.transfer_ref, oi.closed_by_transfer_id,
       ct.transfer_ref AS closed_by_transfer_ref, oi.end_reason, oi.created_at, oi.closed_at
  FROM ownership_interests oi
  LEFT JOIN persons pe ON pe.id = oi.person_id
  LEFT JOIN institutions i ON i.id = oi.institution_id
  LEFT JOIN ownership_transfers st ON st.id = oi.transfer_id
  LEFT JOIN ownership_transfers ct ON ct.id = oi.closed_by_transfer_id
"""


# Constant fragments only; the subject is a bound parameter.
_FOR_SUBJECT = (
    _TRANSFER_SELECT  # noqa: S608
    + """
     WHERE t.requested_by_subject = :s
        OR (t.status = 'APPROVED' AND EXISTS (
                SELECT 1 FROM citizen_profiles cp
                 WHERE cp.person_id = t.to_person_id AND cp.keycloak_subject = :s))
     ORDER BY t.created_at DESC, t.id
    """
)


def _row(cls: Any, r: Any) -> Any:
    return cls(**{name: getattr(r, name) for name in cls.__slots__})


def _interest(r: Any) -> InterestRow:
    return _row(InterestRow, r)  # type: ignore[no-any-return]


# ---------------------------------------------------------------------------
# Citizens and recipients
# ---------------------------------------------------------------------------
_PROFILE_SELECT = """
SELECT cp.person_id, cp.keycloak_subject, pe.display_name,
       cp.transfer_recipient_ref AS recipient_ref
  FROM citizen_profiles cp JOIN persons pe ON pe.id = cp.person_id
"""


async def profile_by_subject(session: AsyncSession, subject: str) -> Profile | None:
    r = (
        await session.execute(
            text(_PROFILE_SELECT + " WHERE cp.keycloak_subject = :s"), {"s": subject}
        )
    ).one_or_none()
    return _row(Profile, r) if r else None


async def profile_by_recipient_ref(session: AsyncSession, recipient_ref: str) -> Profile | None:
    r = (
        await session.execute(
            text(_PROFILE_SELECT + " WHERE cp.transfer_recipient_ref = :r"), {"r": recipient_ref}
        )
    ).one_or_none()
    return _row(Profile, r) if r else None


# ---------------------------------------------------------------------------
# Ownership state
# ---------------------------------------------------------------------------
async def lock_parcel(session: AsyncSession, parcel_id: UUID) -> bool:
    """Row-lock the parcel: serialises transfers with each other and with certificate issuance."""
    row = (
        await session.execute(
            text("SELECT id FROM parcels WHERE id = CAST(:p AS uuid) FOR UPDATE"),
            {"p": str(parcel_id)},
        )
    ).one_or_none()
    return row is not None


async def parcel_ownership(session: AsyncSession, parcel_id: UUID) -> ParcelOwnership | None:
    r = (
        await session.execute(
            text(
                """
                SELECT p.id, p.parcel_ref, p.status, p.ledger_status, d.code AS district_code,
                       d.name AS district_name, cm.name AS community_name, p.area_sqm,
                       p.registered_at, rd.id AS decision_id, a.id AS anchor_id,
                       a.anchor_key, a.status AS anchor_status, a.payload_sha256
                  FROM parcels p
                  JOIN districts d ON d.id = p.district_id
                  LEFT JOIN communities cm ON cm.id = p.community_id
                  LEFT JOIN registration_decisions rd
                    ON rd.parcel_id = p.id AND rd.decision = 'APPROVED'
                  LEFT JOIN registration_anchors a
                    ON a.parcel_id = p.id AND a.event_type = 'INITIAL_REGISTRATION'
                 WHERE p.id = CAST(:p AS uuid)
                """
            ),
            {"p": str(parcel_id)},
        )
    ).one_or_none()
    if r is None:
        return None
    rows = await session.execute(
        text(
            _INTEREST_SELECT
            + " WHERE oi.parcel_id = CAST(:p AS uuid) AND oi.is_current ORDER BY oi.created_at, oi.id"
        ),
        {"p": str(parcel_id)},
    )
    return ParcelOwnership(
        parcel_id=r.id,
        parcel_ref=r.parcel_ref,
        parcel_status=r.status,
        ledger_status=r.ledger_status,
        district_code=r.district_code,
        district_name=r.district_name,
        community_name=r.community_name,
        area_sqm=r.area_sqm,
        registered_at=r.registered_at,
        registration_decision_id=r.decision_id,
        registration_anchor_id=r.anchor_id,
        registration_anchor_key=r.anchor_key,
        registration_anchor_status=r.anchor_status,
        registration_payload_sha256=r.payload_sha256,
        current=tuple(_interest(i) for i in rows),
    )


async def ownership_chronology(session: AsyncSession, parcel_id: UUID) -> list[InterestRow]:
    """Every interest the parcel has ever had, oldest first (never deleted, never rewritten)."""
    rows = await session.execute(
        text(
            _INTEREST_SELECT
            + " WHERE oi.parcel_id = CAST(:p AS uuid) ORDER BY oi.start_date, oi.created_at, oi.id"
        ),
        {"p": str(parcel_id)},
    )
    return [_interest(r) for r in rows]


async def get_interest(session: AsyncSession, interest_id: UUID) -> InterestRow | None:
    r = (
        await session.execute(
            text(_INTEREST_SELECT + " WHERE oi.id = CAST(:i AS uuid)"), {"i": str(interest_id)}
        )
    ).one_or_none()
    return _interest(r) if r else None


async def holdings_for_subject(session: AsyncSession, subject: str) -> list[HoldingRow]:
    rows = await session.execute(
        text(
            """
            SELECT p.id AS parcel_id, p.parcel_ref, d.name AS district_name,
                   cm.name AS community_name, p.area_sqm, p.ledger_status,
                   oi.id AS interest_id, oi.interest_type, oi.share_numerator,
                   oi.share_denominator, oi.start_date, oi.source_event,
                   oi.registration_decision_id, oi.transfer_id
              FROM ownership_interests oi
              JOIN citizen_profiles cp ON cp.person_id = oi.person_id
              JOIN parcels p ON p.id = oi.parcel_id
              JOIN districts d ON d.id = p.district_id
              LEFT JOIN communities cm ON cm.id = p.community_id
             WHERE cp.keycloak_subject = :s AND oi.is_current AND p.status = 'REGISTERED'
             ORDER BY p.parcel_ref
            """
        ),
        {"s": subject},
    )
    return [_row(HoldingRow, r) for r in rows]


async def ownership_share_rule_immediate(session: AsyncSession) -> None:
    """Evaluate the share-total rule at statement time so a breach is translatable."""
    await session.execute(text("SET CONSTRAINTS ownership_interests_share_total IMMEDIATE"))


async def close_interest_for_transfer(
    session: AsyncSession,
    *,
    interest_id: UUID,
    transfer_id: UUID,
    end_date: date,
    subject: str,
) -> bool:
    """Close the previous owner's interest. It is never edited, reopened or deleted."""
    result = await session.execute(
        text(
            """
            UPDATE ownership_interests
               SET is_current = false, end_date = :end, closed_by_subject = :subject,
                   closed_by_transfer_id = CAST(:t AS uuid), end_reason = 'TRANSFER'
             WHERE id = CAST(:i AS uuid) AND is_current
            """
        ),
        {"i": str(interest_id), "t": str(transfer_id), "end": end_date, "subject": subject},
    )
    return (result.rowcount or 0) == 1  # type: ignore[attr-defined]


async def insert_transfer_interest(
    session: AsyncSession,
    *,
    parcel_id: UUID,
    person_id: UUID,
    interest_type: str,
    share_numerator: int,
    share_denominator: int,
    start_date: date,
    transfer_id: UUID,
    subject: str,
) -> UUID:
    """The transferee's new interest: a new identity, never a reused one."""
    return (
        await session.execute(
            text(
                """
                INSERT INTO ownership_interests
                    (parcel_id, person_id, interest_type, share_numerator, share_denominator,
                     start_date, source_event, created_by_subject, transfer_id)
                VALUES (CAST(:parcel AS uuid), CAST(:person AS uuid), :type, :num, :den,
                        :start, 'TRANSFER', :subject, CAST(:t AS uuid))
                RETURNING id
                """
            ),
            {
                "parcel": str(parcel_id),
                "person": str(person_id),
                "type": interest_type,
                "num": share_numerator,
                "den": share_denominator,
                "start": start_date,
                "subject": subject,
                "t": str(transfer_id),
            },
        )
    ).scalar_one()


# ---------------------------------------------------------------------------
# Transfers
# ---------------------------------------------------------------------------
async def insert_transfer(session: AsyncSession, **values: Any) -> UUID | None:
    """Insert a SUBMITTED transfer; None when a unique key (replay, active transfer) exists."""
    return (
        await session.execute(
            text(
                """
                INSERT INTO ownership_transfers
                    (id, transfer_ref, parcel_id, from_interest_id, from_person_id,
                     expected_ownership_state_ref, to_person_id, to_recipient_ref,
                     to_ownership_state_ref, interest_type, share_numerator, share_denominator,
                     notes, request_canonical, request_sha256, requested_by_subject,
                     requested_at, idempotency_key, request_fingerprint, correlation_id)
                VALUES (CAST(:id AS uuid), :transfer_ref, CAST(:parcel_id AS uuid),
                        CAST(:from_interest_id AS uuid), CAST(:from_person_id AS uuid),
                        :expected_ref, CAST(:to_person_id AS uuid), :to_recipient_ref,
                        :to_ref, :interest_type, :num, :den, :notes, :request_canonical,
                        :request_sha256, :subject, :requested_at, :key, :fingerprint,
                        :correlation_id)
                ON CONFLICT DO NOTHING
                RETURNING id
                """
            ),
            {k: (str(v) if isinstance(v, UUID) else v) for k, v in values.items()},
        )
    ).scalar_one_or_none()


async def get_transfer(
    session: AsyncSession, transfer_id: UUID, *, for_update: bool = False
) -> TransferRow | None:
    sql = _TRANSFER_SELECT + " WHERE t.id = CAST(:id AS uuid)"
    if for_update:
        sql += " FOR UPDATE OF t"
    r = (await session.execute(text(sql), {"id": str(transfer_id)})).one_or_none()
    return _row(TransferRow, r) if r else None


async def find_by_requester_key(
    session: AsyncSession, subject: str, key: str
) -> TransferRow | None:
    r = (
        await session.execute(
            text(
                _TRANSFER_SELECT + " WHERE t.requested_by_subject = :s AND t.idempotency_key = :k"
            ),
            {"s": subject, "k": key},
        )
    ).one_or_none()
    return _row(TransferRow, r) if r else None


async def find_active_for_parcel(session: AsyncSession, parcel_id: UUID) -> TransferRow | None:
    r = (
        await session.execute(
            text(
                _TRANSFER_SELECT
                + " WHERE t.parcel_id = CAST(:p AS uuid) AND t.status IN ('SUBMITTED', 'UNDER_REVIEW')"
            ),
            {"p": str(parcel_id)},
        )
    ).one_or_none()
    return _row(TransferRow, r) if r else None


async def list_for_parcel(session: AsyncSession, parcel_id: UUID) -> list[TransferRow]:
    rows = await session.execute(
        text(
            _TRANSFER_SELECT + " WHERE t.parcel_id = CAST(:p AS uuid) ORDER BY t.created_at, t.id"
        ),
        {"p": str(parcel_id)},
    )
    return [_row(TransferRow, r) for r in rows]


#: PR2-M1: the officer queue lists only transfers of parcels inside the caller's scope.
_QUEUE_SCOPE = scope_sql(
    "qp.district_id",
    "qp.community_id",
    "(SELECT qc.administrative_area_id FROM communities qc WHERE qc.id = qp.community_id)",
)
# Constant fragments only; the scope values are bound parameters.
_QUEUE_SCOPE_EXISTS = (
    "EXISTS (SELECT 1 FROM parcels qp "  # noqa: S608
    "WHERE qp.id = t.parcel_id AND " + _QUEUE_SCOPE + ")"
)


async def list_queue(
    session: AsyncSession, statuses: list[str], limit: int, offset: int, scope: ScopeSet
) -> tuple[list[TransferRow], int]:
    params = {"s": statuses, **scope.sql_params()}
    total = (
        await session.execute(
            text(
                "SELECT count(*) FROM ownership_transfers t "  # noqa: S608
                "WHERE t.status = ANY(CAST(:s AS text[])) AND " + _QUEUE_SCOPE_EXISTS
            ),
            params,
        )
    ).scalar_one()
    rows = await session.execute(
        text(
            _TRANSFER_SELECT
            + " WHERE t.status = ANY(CAST(:s AS text[])) AND "
            + _QUEUE_SCOPE_EXISTS
            + " ORDER BY t.requested_at, t.id LIMIT :limit OFFSET :offset"
        ),
        {**params, "limit": limit, "offset": offset},
    )
    return [_row(TransferRow, r) for r in rows], int(total)


async def list_for_subject(session: AsyncSession, subject: str) -> list[TransferRow]:
    """Transfers the caller requested, and APPROVED transfers to the caller."""
    rows = await session.execute(text(_FOR_SUBJECT), {"s": subject})
    return [_row(TransferRow, r) for r in rows]


_TRANSFER_UPDATABLE = frozenset(
    {
        "status",
        "review_started_at",
        "review_started_by_subject",
        "cancelled_at",
        "cancelled_by_subject",
        "approved_at",
        "effective_date",
        "to_interest_id",
        "superseded_certificate_id",
        "rejected_at",
    }
)


async def update_transfer(
    session: AsyncSession, transfer_id: UUID, expected_version: int, **fields: Any
) -> bool:
    """Apply `fields` only if the row is still at `expected_version` (optimistic concurrency)."""
    unknown = set(fields) - _TRANSFER_UPDATABLE
    if unknown:
        raise ValueError(f"not updatable: {sorted(unknown)}")
    params: dict[str, Any] = {k: (str(v) if isinstance(v, UUID) else v) for k, v in fields.items()}
    assignments = ", ".join(
        f"{name} = CAST(:{name} AS uuid)" if name.endswith("_id") else f"{name} = :{name}"
        for name in fields
    )
    params.update(id=str(transfer_id), version=expected_version)
    # Column names come only from the allow-list above; values are bound parameters.
    sql = (
        f"UPDATE ownership_transfers SET {assignments} "  # noqa: S608
        "WHERE id = CAST(:id AS uuid) AND version = :version"
    )
    result = await session.execute(text(sql), params)
    return (result.rowcount or 0) == 1  # type: ignore[attr-defined]


# ---------------------------------------------------------------------------
# Decisions and history
# ---------------------------------------------------------------------------
async def insert_decision(session: AsyncSession, **values: Any) -> UUID:
    return (
        await session.execute(
            text(
                """
                INSERT INTO ownership_transfer_decisions
                    (transfer_id, decision, transfer_version, reason, internal_note,
                     registration_check, previous_transfer_check, decided_by_subject,
                     decided_at, idempotency_key, request_sha256)
                VALUES (CAST(:transfer_id AS uuid), :decision, :transfer_version, :reason,
                        :internal_note, :registration_check, :previous_transfer_check,
                        :decided_by_subject, :decided_at, :idempotency_key, :request_sha256)
                RETURNING id
                """
            ),
            {k: (str(v) if isinstance(v, UUID) else v) for k, v in values.items()},
        )
    ).scalar_one()


async def find_decision(session: AsyncSession, transfer_id: UUID) -> DecisionRow | None:
    r = (
        await session.execute(
            text(
                """
                SELECT id, transfer_id, decision, transfer_version, reason, internal_note,
                       registration_check, previous_transfer_check, decided_by_subject,
                       decided_at, idempotency_key, request_sha256
                  FROM ownership_transfer_decisions WHERE transfer_id = CAST(:t AS uuid)
                """
            ),
            {"t": str(transfer_id)},
        )
    ).one_or_none()
    return _row(DecisionRow, r) if r else None


async def add_event(
    session: AsyncSession,
    transfer_id: UUID,
    event_type: str,
    actor_subject: str,
    correlation_id: str | None,
    details: dict[str, Any] | None = None,
    *,
    from_status: str | None = None,
    to_status: str | None = None,
) -> None:
    await session.execute(
        text(
            """
            INSERT INTO ownership_transfer_events
                (transfer_id, event_type, from_status, to_status, actor_subject,
                 correlation_id, details)
            VALUES (CAST(:t AS uuid), :e, :f, :to, :a, :c, CAST(:d AS jsonb))
            """
        ),
        {
            "t": str(transfer_id),
            "e": event_type,
            "f": from_status,
            "to": to_status,
            "a": actor_subject,
            "c": correlation_id,
            "d": json.dumps(details or {}, sort_keys=True, default=str),
        },
    )


async def list_events(session: AsyncSession, transfer_id: UUID) -> list[TransferEventRow]:
    rows = await session.execute(
        text(
            """
            SELECT id, event_type, from_status, to_status, occurred_at, actor_subject, details
              FROM ownership_transfer_events
             WHERE transfer_id = CAST(:t AS uuid)
             ORDER BY occurred_at, id
            """
        ),
        {"t": str(transfer_id)},
    )
    return [
        TransferEventRow(
            id=r.id,
            event_type=r.event_type,
            from_status=r.from_status,
            to_status=r.to_status,
            occurred_at=r.occurred_at,
            actor_subject=r.actor_subject,
            details=r.details if isinstance(r.details, dict) else json.loads(r.details or "{}"),
        )
        for r in rows
    ]


async def last_event_type(session: AsyncSession, transfer_id: UUID) -> str | None:
    return (
        await session.execute(
            text(
                "SELECT event_type FROM ownership_transfer_events "
                "WHERE transfer_id = CAST(:t AS uuid) ORDER BY occurred_at DESC, id DESC LIMIT 1"
            ),
            {"t": str(transfer_id)},
        )
    ).scalar_one_or_none()


# ---------------------------------------------------------------------------
# Transfer anchors
# ---------------------------------------------------------------------------
async def insert_anchor(session: AsyncSession, **values: Any) -> UUID | None:
    return (
        await session.execute(
            text(
                """
                INSERT INTO transfer_anchors
                    (transfer_id, parcel_id, anchor_key, anchor_schema, canonical_payload,
                     payload_sha256, ownership_state_canonical, ownership_state_sha256,
                     ledger_input, ledger_input_sha256, channel_name, chaincode_name,
                     requested_by_subject, correlation_id)
                VALUES (CAST(:transfer_id AS uuid), CAST(:parcel_id AS uuid), :anchor_key,
                        :anchor_schema, :canonical_payload, :payload_sha256,
                        :ownership_state_canonical, :ownership_state_sha256, :ledger_input,
                        :ledger_input_sha256, :channel_name, :chaincode_name,
                        :requested_by_subject, :correlation_id)
                ON CONFLICT DO NOTHING
                RETURNING id
                """
            ),
            {k: (str(v) if isinstance(v, UUID) else v) for k, v in values.items()},
        )
    ).scalar_one_or_none()


async def find_anchor(
    session: AsyncSession, transfer_id: UUID, *, for_update: bool = False
) -> TransferAnchorRow | None:
    sql = _ANCHOR_SELECT + " WHERE a.transfer_id = CAST(:t AS uuid)"
    if for_update:
        sql += " FOR UPDATE OF a"
    r = (await session.execute(text(sql), {"t": str(transfer_id)})).one_or_none()
    return _row(TransferAnchorRow, r) if r else None


async def get_anchor(session: AsyncSession, anchor_id: UUID) -> TransferAnchorRow | None:
    r = (
        await session.execute(
            text(_ANCHOR_SELECT + " WHERE a.id = CAST(:id AS uuid)"), {"id": str(anchor_id)}
        )
    ).one_or_none()
    return _row(TransferAnchorRow, r) if r else None


async def claim_anchor(
    session: AsyncSession,
    *,
    worker_id: str,
    lease_seconds: float,
    anchor_id: UUID | None = None,
) -> TransferAnchorRow | None:
    """Lease the next due transfer anchor (or `anchor_id`), skipping rows others hold."""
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
                # `where` is assembled only from constant fragments; values are bound.
                f"""
                WITH next AS (
                    SELECT a.id FROM transfer_anchors a
                     WHERE {where}
                     ORDER BY a.next_attempt_at, a.id
                     LIMIT 1
                     FOR UPDATE SKIP LOCKED
                )
                UPDATE transfer_anchors a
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


_ANCHOR_UPDATABLE = frozenset(
    {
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
)


async def update_anchor(
    session: AsyncSession, anchor_id: UUID, worker_id: str | None, **fields: Any
) -> bool:
    """Apply `fields`; when `worker_id` is given, only while that worker holds the lease."""
    unknown = set(fields) - _ANCHOR_UPDATABLE
    if unknown:
        raise ValueError(f"not updatable: {sorted(unknown)}")
    assignments = ", ".join(f"{name} = :{name}" for name in fields)
    params = {**fields, "id": str(anchor_id)}
    # Column names come only from the allow-list above; values are bound parameters.
    sql = f"UPDATE transfer_anchors SET {assignments} WHERE id = CAST(:id AS uuid)"  # noqa: S608
    if worker_id is not None:
        sql += " AND locked_by = :worker"
        params["worker"] = worker_id
    result = await session.execute(text(sql), params)
    return (result.rowcount or 0) == 1  # type: ignore[attr-defined]


async def abandon_open_attempts(session: AsyncSession, anchor_id: UUID) -> int:
    result = await session.execute(
        text(
            """
            UPDATE blockchain_transactions
               SET finished_at = clock_timestamp(), outcome = 'ABANDONED'
             WHERE transfer_anchor_id = CAST(:a AS uuid) AND finished_at IS NULL
            """
        ),
        {"a": str(anchor_id)},
    )
    return result.rowcount or 0  # type: ignore[attr-defined]


async def insert_attempt(
    session: AsyncSession,
    *,
    anchor: TransferAnchorRow,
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
                    (transfer_anchor_id, attempt_no, operation, channel_name, chaincode_name,
                     chaincode_function, worker_id, correlation_id)
                VALUES (CAST(:a AS uuid), :attempt, :operation, :channel, :chaincode,
                        :function, :worker, :correlation)
                RETURNING id
                """
            ),
            {
                "a": str(anchor.id),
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


async def list_attempts(session: AsyncSession, anchor_id: UUID) -> list[AttemptRow]:
    rows = await session.execute(
        text(
            """
            SELECT attempt_no, operation, worker_id, started_at, finished_at, outcome,
                   fabric_tx_id, block_number, error_class, error_submitted
              FROM blockchain_transactions
             WHERE transfer_anchor_id = CAST(:a AS uuid)
             ORDER BY started_at, attempt_no, operation
            """
        ),
        {"a": str(anchor_id)},
    )
    return [_row(AttemptRow, r) for r in rows]


async def transfers_awaiting_replacement(session: AsyncSession, limit: int) -> list[UUID]:
    """APPROVED transfers whose anchor is ANCHORED and that have no replacement certificate yet."""
    rows = await session.execute(
        text(
            """
            SELECT t.id
              FROM ownership_transfers t
              JOIN transfer_anchors a ON a.transfer_id = t.id AND a.status = 'ANCHORED'
              JOIN ownership_interests oi ON oi.id = t.to_interest_id AND oi.is_current
             WHERE t.status = 'APPROVED'
               AND NOT EXISTS (SELECT 1 FROM certificates c WHERE c.transfer_id = t.id)
             ORDER BY a.confirmed_at, t.id
             LIMIT :limit
            """
        ),
        {"limit": limit},
    )
    return [r.id for r in rows]


async def previous_approved_transfer(
    session: AsyncSession, parcel_id: UUID, state_ref: str
) -> TransferRow | None:
    """The APPROVED transfer that produced `state_ref`, if the state came from a transfer."""
    r = (
        await session.execute(
            text(
                _TRANSFER_SELECT
                + " WHERE t.parcel_id = CAST(:p AS uuid) AND t.status = 'APPROVED'"
                + " AND t.to_ownership_state_ref = :ref"
            ),
            {"p": str(parcel_id), "ref": state_ref},
        )
    ).one_or_none()
    return _row(TransferRow, r) if r else None


async def certificate_numbers(session: AsyncSession, ids: list[UUID]) -> dict[UUID, str]:
    if not ids:
        return {}
    rows = await session.execute(
        text(
            "SELECT id, certificate_number FROM certificates WHERE id = ANY(CAST(:ids AS uuid[]))"
        ),
        {"ids": [str(i) for i in ids]},
    )
    return {r.id: r.certificate_number for r in rows}
