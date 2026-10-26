"""Certificate persistence (PR1-M8). Raw SQL with bound parameters only.

The database enforces the invariants (triggers in migration 0011): an immutable
snapshot, a write-once artefact, the lifecycle transitions, ISSUED only after a
confirmed ledger commitment, and at most one live certificate per parcel. This
module never relaxes them; it only reads and applies permitted changes.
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

LIVE_STATUSES = ("PREPARING", "PENDING_ANCHOR", "ISSUED")


# ---------------------------------------------------------------------------
# Rows
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class CertificateRow:
    id: UUID
    certificate_number: str
    public_verification_id: str
    certificate_schema: str
    snapshot_schema: str
    template_version: str
    issuance_context: str
    parcel_id: UUID
    parcel_ref: str
    registration_decision_id: UUID
    registration_application_id: UUID
    registration_anchor_id: UUID
    ownership_state_ref: str
    snapshot_canonical: str
    snapshot_sha256: str
    generated_at: datetime
    status: str
    pdf_object_key: str | None
    pdf_sha256: str | None
    pdf_size_bytes: int | None
    pdf_etag: str | None
    pdf_stored_at: datetime | None
    issued_at: datetime | None
    revoked_at: datetime | None
    revoked_by_subject: str | None
    revocation_reason_code: str | None
    revocation_reason: str | None
    superseded_at: datetime | None
    superseded_by_certificate_id: UUID | None
    failed_at: datetime | None
    failure_class: str | None
    requested_by_subject: str
    idempotency_key: str
    request_sha256: str
    created_at: datetime
    updated_at: datetime
    version: int
    #: PR1-M9: the transfer a replacement certificate follows, and the certificate it replaces.
    transfer_id: UUID | None = None
    supersedes_certificate_id: UUID | None = None

    @property
    def snapshot(self) -> dict[str, Any]:
        return json.loads(self.snapshot_canonical)


@dataclass(frozen=True, slots=True)
class LedgerEventRow:
    id: UUID
    certificate_id: UUID
    certificate_number: str
    parcel_id: UUID
    registration_application_id: UUID
    event_kind: str
    ledger_key: str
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
class HistoryRow:
    id: UUID
    event_type: str
    occurred_at: datetime
    actor_subject: str
    details: dict[str, Any]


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
class OwnerSource:
    display_name: str
    party_type: str
    interest_type: str
    share_numerator: int
    share_denominator: int
    is_current: bool


@dataclass(frozen=True, slots=True)
class CertificateSource:
    """Authoritative registration state a certificate is prepared from."""

    parcel_id: UUID
    parcel_ref: str
    parcel_status: str
    ledger_status: str
    district_code: str
    district_name: str
    community_name: str | None
    area_sqm: Decimal
    measurement_srid: int
    land_use: str | None
    tenure_type: str | None
    registered_at: datetime | None
    registration_date: date | None
    registration_decision_id: UUID | None
    registration_application_id: UUID | None
    application_reference: str | None
    applicant_subject: str | None
    anchor_id: UUID | None
    anchor_key: str | None
    anchor_status: str | None
    anchor_payload_sha256: str | None
    anchor_tx_id: str | None
    ownership_state_ref: str | None
    owners: tuple[OwnerSource, ...]


_CERT_SELECT = """
SELECT c.id, c.certificate_number, c.public_verification_id, c.certificate_schema,
       c.snapshot_schema, c.template_version, c.issuance_context, c.parcel_id, p.parcel_ref,
       c.registration_decision_id, c.registration_application_id, c.registration_anchor_id,
       c.ownership_state_ref, c.snapshot_canonical, c.snapshot_sha256, c.generated_at, c.status,
       c.pdf_object_key, c.pdf_sha256, c.pdf_size_bytes, c.pdf_etag, c.pdf_stored_at,
       c.issued_at, c.revoked_at, c.revoked_by_subject, c.revocation_reason_code,
       c.revocation_reason, c.superseded_at, c.superseded_by_certificate_id, c.failed_at,
       c.failure_class, c.requested_by_subject, c.idempotency_key, c.request_sha256,
       c.created_at, c.updated_at, c.version, c.transfer_id, c.supersedes_certificate_id
  FROM certificates c
  JOIN parcels p ON p.id = c.parcel_id
"""

_EVENT_SELECT = """
SELECT e.id, e.certificate_id, c.certificate_number, c.parcel_id, c.registration_application_id,
       e.event_kind, e.ledger_key, e.ledger_input, e.ledger_input_sha256, e.channel_name,
       e.chaincode_name, e.chaincode_function, e.status, e.attempt_count, e.next_attempt_at,
       e.locked_until, e.locked_by, e.fabric_tx_id, e.block_number, e.ledger_tx_timestamp,
       e.submitted_at, e.confirmed_at, e.last_error_class, e.last_error_detail, e.last_error_at,
       e.requested_by_subject, e.created_at, e.updated_at
  FROM certificate_ledger_events e
  JOIN certificates c ON c.id = e.certificate_id
"""


#: PR1-M9: a citizen sees the certificates that represent THEIR OWN interest -
#: current or historical - and never another owner's certificate of the same
#: parcel (which carries that owner's name). An initial-registration
#: certificate represents the interest opened by its registration decision; a
#: replacement certificate represents the interest opened by its transfer.
_HELD_BY_SUBJECT = """
   EXISTS (
        SELECT 1 FROM ownership_interests oi
          JOIN citizen_profiles cp ON cp.person_id = oi.person_id
         WHERE oi.parcel_id = c.parcel_id AND cp.keycloak_subject = :s
           AND ((c.issuance_context = 'INITIAL_REGISTRATION'
                 AND oi.registration_decision_id = c.registration_decision_id)
             OR (c.issuance_context = 'TRANSFER' AND oi.transfer_id = c.transfer_id)))
"""

_OWNED_BY_SUBJECT = (
    " WHERE c.status IN ('ISSUED', 'REVOKED', 'SUPERSEDED') AND"
    + _HELD_BY_SUBJECT
    + " ORDER BY c.created_at DESC, c.id"
)
# Constant fragments only; the subject and certificate id are bound parameters.
_HELD_CERTIFICATE_EXISTS = (
    "SELECT EXISTS (SELECT 1 FROM certificates c WHERE c.id = CAST(:c AS uuid) AND"  # noqa: S608
    + _HELD_BY_SUBJECT
    + ")"
)


def _cert(r: Any) -> CertificateRow:
    return CertificateRow(**{name: getattr(r, name) for name in CertificateRow.__slots__})


def _event(r: Any) -> LedgerEventRow:
    return LedgerEventRow(**{name: getattr(r, name) for name in LedgerEventRow.__slots__})


# ---------------------------------------------------------------------------
# Source facts
# ---------------------------------------------------------------------------
async def lock_parcel(session: AsyncSession, parcel_id: UUID) -> bool:
    """Serialise certificate preparation per parcel (row lock on the parcel)."""
    row = (
        await session.execute(
            text("SELECT id FROM parcels WHERE id = CAST(:p AS uuid) FOR UPDATE"),
            {"p": str(parcel_id)},
        )
    ).one_or_none()
    return row is not None


async def certificate_source(session: AsyncSession, parcel_id: UUID) -> CertificateSource | None:
    r = (
        await session.execute(
            text(
                """
                SELECT p.id, p.parcel_ref, p.status, p.ledger_status, d.code AS district_code,
                       d.name AS district_name, cm.name AS community_name, p.area_sqm,
                       p.measurement_srid, p.land_use, p.tenure_type, p.registered_at,
                       (p.registered_at AT TIME ZONE 'UTC')::date AS registration_date,
                       rd.id AS decision_id, rd.application_id, ra.reference_no,
                       ra.applicant_subject, a.id AS anchor_id, a.anchor_key,
                       a.status AS anchor_status, a.payload_sha256, a.fabric_tx_id,
                       a.ownership_state_ref
                  FROM parcels p
                  JOIN districts d ON d.id = p.district_id
                  LEFT JOIN communities cm ON cm.id = p.community_id
                  LEFT JOIN registration_decisions rd
                    ON rd.parcel_id = p.id AND rd.decision = 'APPROVED'
                  LEFT JOIN registration_applications ra ON ra.id = rd.application_id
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
    owners: tuple[OwnerSource, ...] = ()
    if r.decision_id is not None:
        rows = await session.execute(
            text(
                """
                SELECT COALESCE(pe.display_name, i.name) AS display_name,
                       CASE WHEN oi.person_id IS NOT NULL THEN 'PERSON' ELSE 'INSTITUTION' END
                           AS party_type,
                       oi.interest_type, oi.share_numerator, oi.share_denominator, oi.is_current
                  FROM ownership_interests oi
                  LEFT JOIN persons pe ON pe.id = oi.person_id
                  LEFT JOIN institutions i ON i.id = oi.institution_id
                 WHERE oi.parcel_id = CAST(:p AS uuid)
                   AND oi.registration_decision_id = CAST(:d AS uuid)
                 ORDER BY oi.id
                """
            ),
            {"p": str(parcel_id), "d": str(r.decision_id)},
        )
        owners = tuple(
            OwnerSource(
                display_name=o.display_name,
                party_type=o.party_type,
                interest_type=o.interest_type,
                share_numerator=o.share_numerator,
                share_denominator=o.share_denominator,
                is_current=o.is_current,
            )
            for o in rows
        )
    return CertificateSource(
        parcel_id=r.id,
        parcel_ref=r.parcel_ref,
        parcel_status=r.status,
        ledger_status=r.ledger_status,
        district_code=r.district_code,
        district_name=r.district_name,
        community_name=r.community_name,
        area_sqm=r.area_sqm,
        measurement_srid=r.measurement_srid,
        land_use=r.land_use,
        tenure_type=r.tenure_type,
        registered_at=r.registered_at,
        registration_date=r.registration_date,
        registration_decision_id=r.decision_id,
        registration_application_id=r.application_id,
        application_reference=r.reference_no,
        applicant_subject=r.applicant_subject,
        anchor_id=r.anchor_id,
        anchor_key=r.anchor_key,
        anchor_status=r.anchor_status,
        anchor_payload_sha256=r.payload_sha256,
        anchor_tx_id=r.fabric_tx_id,
        ownership_state_ref=r.ownership_state_ref,
        owners=owners,
    )


# ---------------------------------------------------------------------------
# Certificates
# ---------------------------------------------------------------------------
async def get_certificate(
    session: AsyncSession, certificate_id: UUID, *, for_update: bool = False
) -> CertificateRow | None:
    sql = _CERT_SELECT + " WHERE c.id = CAST(:id AS uuid)"
    if for_update:
        sql += " FOR UPDATE OF c"
    r = (await session.execute(text(sql), {"id": str(certificate_id)})).one_or_none()
    return _cert(r) if r else None


async def find_live_certificate(
    session: AsyncSession, parcel_id: UUID, *, for_update: bool = False
) -> CertificateRow | None:
    sql = _CERT_SELECT + (
        " WHERE c.parcel_id = CAST(:p AS uuid)"
        " AND c.status IN ('PREPARING', 'PENDING_ANCHOR', 'ISSUED')"
    )
    if for_update:
        sql += " FOR UPDATE OF c"
    r = (await session.execute(text(sql), {"p": str(parcel_id)})).one_or_none()
    return _cert(r) if r else None


async def find_by_idempotency_key(
    session: AsyncSession, parcel_id: UUID, key: str
) -> CertificateRow | None:
    r = (
        await session.execute(
            text(_CERT_SELECT + " WHERE c.parcel_id = CAST(:p AS uuid) AND c.idempotency_key = :k"),
            {"p": str(parcel_id), "k": key},
        )
    ).one_or_none()
    return _cert(r) if r else None


async def find_by_public_id(session: AsyncSession, public_id: str) -> CertificateRow | None:
    r = (
        await session.execute(
            text(_CERT_SELECT + " WHERE c.public_verification_id = :v"), {"v": public_id}
        )
    ).one_or_none()
    return _cert(r) if r else None


async def find_by_number(session: AsyncSession, number: str) -> CertificateRow | None:
    r = (
        await session.execute(
            text(_CERT_SELECT + " WHERE c.certificate_number = :n"), {"n": number}
        )
    ).one_or_none()
    return _cert(r) if r else None


async def list_for_parcel(session: AsyncSession, parcel_id: UUID) -> list[CertificateRow]:
    rows = await session.execute(
        text(_CERT_SELECT + " WHERE c.parcel_id = CAST(:p AS uuid) ORDER BY c.created_at, c.id"),
        {"p": str(parcel_id)},
    )
    return [_cert(r) for r in rows]


async def list_owned_by_subject(session: AsyncSession, subject: str) -> list[CertificateRow]:
    """Certificates that represent an interest the caller holds or held.

    Ownership is resolved through the citizen's linked person record, not the
    applicant field. After a PR1-M9 transfer the previous owner still sees
    their own (now SUPERSEDED) certificate and the new owner sees only the
    replacement - never the previous owner's certificate.
    """
    rows = await session.execute(text(_CERT_SELECT + _OWNED_BY_SUBJECT), {"s": subject})
    return [_cert(r) for r in rows]


async def subject_holds_certificate(
    session: AsyncSession, subject: str, certificate_id: UUID
) -> bool:
    """Object-level check: the certificate represents the caller's own (current or past) interest."""
    return bool(
        (
            await session.execute(
                text(_HELD_CERTIFICATE_EXISTS),
                {"c": str(certificate_id), "s": subject},
            )
        ).scalar()
    )


async def transfer_owners(session: AsyncSession, transfer_id: UUID) -> tuple[OwnerSource, ...]:
    """The owner of record a replacement certificate shows: the interest the transfer opened."""
    rows = await session.execute(
        text(
            """
            SELECT COALESCE(pe.display_name, i.name) AS display_name,
                   CASE WHEN oi.person_id IS NOT NULL THEN 'PERSON' ELSE 'INSTITUTION' END
                       AS party_type,
                   oi.interest_type, oi.share_numerator, oi.share_denominator, oi.is_current
              FROM ownership_interests oi
              LEFT JOIN persons pe ON pe.id = oi.person_id
              LEFT JOIN institutions i ON i.id = oi.institution_id
             WHERE oi.transfer_id = CAST(:t AS uuid)
             ORDER BY oi.id
            """
        ),
        {"t": str(transfer_id)},
    )
    return tuple(
        OwnerSource(
            display_name=o.display_name,
            party_type=o.party_type,
            interest_type=o.interest_type,
            share_numerator=o.share_numerator,
            share_denominator=o.share_denominator,
            is_current=o.is_current,
        )
        for o in rows
    )


async def find_for_transfer(session: AsyncSession, transfer_id: UUID) -> list[CertificateRow]:
    rows = await session.execute(
        text(_CERT_SELECT + " WHERE c.transfer_id = CAST(:t AS uuid) ORDER BY c.created_at, c.id"),
        {"t": str(transfer_id)},
    )
    return [_cert(r) for r in rows]


async def find_successor(session: AsyncSession, certificate_id: UUID) -> CertificateRow | None:
    """The ISSUED replacement of a superseded certificate, if it exists yet."""
    r = (
        await session.execute(
            text(
                _CERT_SELECT
                + " WHERE c.supersedes_certificate_id = CAST(:c AS uuid) AND c.status = 'ISSUED'"
            ),
            {"c": str(certificate_id)},
        )
    ).one_or_none()
    return _cert(r) if r else None


async def mark_superseded(
    session: AsyncSession, certificate_id: UUID, *, superseded_at: datetime
) -> bool:
    """ISSUED -> SUPERSEDED (PR1-M9). The database requires an approved transfer naming it."""
    result = await session.execute(
        text(
            """
            UPDATE certificates SET status = 'SUPERSEDED', superseded_at = :at
             WHERE id = CAST(:id AS uuid) AND status = 'ISSUED'
            """
        ),
        {"id": str(certificate_id), "at": superseded_at},
    )
    return (result.rowcount or 0) == 1  # type: ignore[attr-defined]


async def link_successor(session: AsyncSession, superseded_id: UUID, successor_id: UUID) -> bool:
    """Write the successor link once the replacement is ISSUED (the only change to a SUPERSEDED row)."""
    result = await session.execute(
        text(
            """
            UPDATE certificates SET superseded_by_certificate_id = CAST(:s AS uuid)
             WHERE id = CAST(:id AS uuid) AND status = 'SUPERSEDED'
               AND superseded_by_certificate_id IS NULL
            """
        ),
        {"id": str(superseded_id), "s": str(successor_id)},
    )
    return (result.rowcount or 0) == 1  # type: ignore[attr-defined]


async def subject_owns_parcel(session: AsyncSession, subject: str, parcel_id: UUID) -> bool:
    return bool(
        (
            await session.execute(
                text(
                    """
                    SELECT EXISTS (
                        SELECT 1 FROM ownership_interests oi
                          JOIN citizen_profiles cp ON cp.person_id = oi.person_id
                         WHERE oi.parcel_id = CAST(:p AS uuid) AND oi.is_current
                           AND cp.keycloak_subject = :s)
                    """
                ),
                {"p": str(parcel_id), "s": subject},
            )
        ).scalar()
    )


async def insert_certificate(session: AsyncSession, **values: Any) -> UUID | None:
    """Insert a PREPARING certificate; None when any unique key already exists."""
    return (
        await session.execute(
            text(
                """
                INSERT INTO certificates
                    (id, certificate_number, public_verification_id, certificate_schema,
                     snapshot_schema, template_version, issuance_context, parcel_id,
                     registration_decision_id, registration_application_id,
                     registration_anchor_id, ownership_state_ref, snapshot_canonical,
                     snapshot_sha256, generated_at, requested_by_subject, idempotency_key,
                     request_sha256, correlation_id, transfer_id, supersedes_certificate_id)
                VALUES (CAST(:id AS uuid), :number, :public_id, :certificate_schema,
                        :snapshot_schema, :template_version, :issuance_context,
                        CAST(:parcel_id AS uuid), CAST(:decision_id AS uuid),
                        CAST(:application_id AS uuid), CAST(:anchor_id AS uuid),
                        :ownership_state_ref, :snapshot_canonical, :snapshot_sha256,
                        :generated_at, :subject, :key, :request_sha256, :correlation_id,
                        CAST(:transfer_id AS uuid), CAST(:supersedes_id AS uuid))
                ON CONFLICT DO NOTHING
                RETURNING id
                """
            ),
            {
                k: (str(v) if isinstance(v, UUID) else v)
                for k, v in {"transfer_id": None, "supersedes_id": None, **values}.items()
            },
        )
    ).scalar_one_or_none()


async def record_artefact(
    session: AsyncSession,
    certificate_id: UUID,
    *,
    object_key: str,
    sha256: str,
    size_bytes: int,
    etag: str | None,
) -> bool:
    result = await session.execute(
        text(
            """
            UPDATE certificates
               SET status = 'PENDING_ANCHOR', pdf_object_key = :key, pdf_sha256 = :sha,
                   pdf_size_bytes = :size, pdf_etag = :etag, pdf_stored_at = clock_timestamp()
             WHERE id = CAST(:id AS uuid) AND status = 'PREPARING' AND pdf_sha256 IS NULL
            """
        ),
        {
            "id": str(certificate_id),
            "key": object_key,
            "sha": sha256,
            "size": size_bytes,
            "etag": etag,
        },
    )
    return (result.rowcount or 0) == 1  # type: ignore[attr-defined]


async def mark_issued(session: AsyncSession, certificate_id: UUID) -> bool:
    result = await session.execute(
        text(
            """
            UPDATE certificates SET status = 'ISSUED', issued_at = clock_timestamp()
             WHERE id = CAST(:id AS uuid) AND status = 'PENDING_ANCHOR'
            """
        ),
        {"id": str(certificate_id)},
    )
    return (result.rowcount or 0) == 1  # type: ignore[attr-defined]


async def mark_failed(session: AsyncSession, certificate_id: UUID, failure_class: str) -> bool:
    result = await session.execute(
        text(
            """
            UPDATE certificates
               SET status = 'FAILED', failed_at = clock_timestamp(), failure_class = :cls
             WHERE id = CAST(:id AS uuid) AND status IN ('PREPARING', 'PENDING_ANCHOR')
            """
        ),
        {"id": str(certificate_id), "cls": failure_class},
    )
    return (result.rowcount or 0) == 1  # type: ignore[attr-defined]


async def mark_revoked(
    session: AsyncSession,
    certificate_id: UUID,
    *,
    revoked_at: datetime,
    subject: str,
    reason_code: str,
    reason: str,
) -> bool:
    result = await session.execute(
        text(
            """
            UPDATE certificates
               SET status = 'REVOKED', revoked_at = :at, revoked_by_subject = :subject,
                   revocation_reason_code = :code, revocation_reason = :reason
             WHERE id = CAST(:id AS uuid) AND status = 'ISSUED'
            """
        ),
        {
            "id": str(certificate_id),
            "at": revoked_at,
            "subject": subject,
            "code": reason_code,
            "reason": reason,
        },
    )
    return (result.rowcount or 0) == 1  # type: ignore[attr-defined]


_COUNT_SCOPE = scope_sql("p.district_id", "p.community_id", "c.administrative_area_id")


async def status_counts(session: AsyncSession, scope: ScopeSet) -> dict[str, int]:
    """Certificate counts by status inside the caller's jurisdiction (PR2-M1)."""
    rows = await session.execute(
        text(
            # Constant fragments only (scope_sql); the scope values are bound parameters.
            "SELECT x.status, count(*) AS n FROM certificates x "  # noqa: S608
            "JOIN parcels p ON p.id = x.parcel_id "
            "LEFT JOIN communities c ON c.id = p.community_id "
            "WHERE " + _COUNT_SCOPE + " GROUP BY x.status"
        ),
        scope.sql_params(),
    )
    return {r.status: r.n for r in rows}


# ---------------------------------------------------------------------------
# Ledger commitments
# ---------------------------------------------------------------------------
async def insert_ledger_event(
    session: AsyncSession,
    *,
    certificate_id: UUID,
    event_kind: str,
    ledger_key: str,
    ledger_input: str,
    ledger_input_sha256: str,
    channel_name: str,
    chaincode_name: str,
    chaincode_function: str,
    requested_by_subject: str,
    correlation_id: str | None,
) -> UUID | None:
    return (
        await session.execute(
            text(
                """
                INSERT INTO certificate_ledger_events
                    (certificate_id, event_kind, ledger_key, ledger_input, ledger_input_sha256,
                     channel_name, chaincode_name, chaincode_function, requested_by_subject,
                     correlation_id)
                VALUES (CAST(:cert AS uuid), :kind, :key, :input, :sha, :channel, :chaincode,
                        :function, :subject, :correlation)
                ON CONFLICT DO NOTHING
                RETURNING id
                """
            ),
            {
                "cert": str(certificate_id),
                "kind": event_kind,
                "key": ledger_key,
                "input": ledger_input,
                "sha": ledger_input_sha256,
                "channel": channel_name,
                "chaincode": chaincode_name,
                "function": chaincode_function,
                "subject": requested_by_subject,
                "correlation": correlation_id,
            },
        )
    ).scalar_one_or_none()


async def find_ledger_event(
    session: AsyncSession, certificate_id: UUID, event_kind: str, *, for_update: bool = False
) -> LedgerEventRow | None:
    sql = _EVENT_SELECT + " WHERE e.certificate_id = CAST(:c AS uuid) AND e.event_kind = :k"
    if for_update:
        sql += " FOR UPDATE OF e"
    r = (
        await session.execute(text(sql), {"c": str(certificate_id), "k": event_kind})
    ).one_or_none()
    return _event(r) if r else None


async def get_ledger_event(session: AsyncSession, event_id: UUID) -> LedgerEventRow | None:
    r = (
        await session.execute(
            text(_EVENT_SELECT + " WHERE e.id = CAST(:id AS uuid)"), {"id": str(event_id)}
        )
    ).one_or_none()
    return _event(r) if r else None


async def list_ledger_events(session: AsyncSession, certificate_id: UUID) -> list[LedgerEventRow]:
    rows = await session.execute(
        text(_EVENT_SELECT + " WHERE e.certificate_id = CAST(:c AS uuid) ORDER BY e.created_at"),
        {"c": str(certificate_id)},
    )
    return [_event(r) for r in rows]


async def pending_revocation_for_parcel(session: AsyncSession, parcel_id: UUID) -> bool:
    """True while a revocation of one of the parcel's certificates is not yet on the ledger."""
    return bool(
        (
            await session.execute(
                text(
                    """
                    SELECT EXISTS (
                        SELECT 1 FROM certificate_ledger_events e
                          JOIN certificates c ON c.id = e.certificate_id
                         WHERE c.parcel_id = CAST(:p AS uuid) AND e.event_kind = 'REVOKE'
                           AND e.status <> 'ANCHORED')
                    """
                ),
                {"p": str(parcel_id)},
            )
        ).scalar()
    )


async def claim_ledger_event(
    session: AsyncSession,
    *,
    worker_id: str,
    lease_seconds: float,
    event_id: UUID | None = None,
) -> LedgerEventRow | None:
    """Lease the next due commitment (or `event_id`), skipping rows others hold."""
    where = """
        ((e.status IN ('PENDING', 'FAILED_RETRYABLE') AND e.next_attempt_at <= clock_timestamp())
          OR e.status = 'SUBMITTED')
        AND (e.locked_until IS NULL OR e.locked_until < clock_timestamp())
    """
    params: dict[str, Any] = {"worker": worker_id, "lease": lease_seconds}
    if event_id is not None:
        where += " AND e.id = CAST(:id AS uuid)"
        params["id"] = str(event_id)
    claimed = (
        await session.execute(
            text(
                # `where` is assembled only from constant fragments; values are bound.
                f"""
                WITH next AS (
                    SELECT e.id FROM certificate_ledger_events e
                     WHERE {where}
                     ORDER BY e.next_attempt_at, e.id
                     LIMIT 1
                     FOR UPDATE SKIP LOCKED
                )
                UPDATE certificate_ledger_events e
                   SET locked_by = :worker,
                       locked_until = clock_timestamp() + make_interval(secs => :lease)
                  FROM next WHERE e.id = next.id
                RETURNING e.id
                """  # noqa: S608
            ),
            params,
        )
    ).scalar_one_or_none()
    if claimed is None:
        return None
    return await get_ledger_event(session, claimed)


_EVENT_UPDATABLE = frozenset(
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


async def update_ledger_event(
    session: AsyncSession, event_id: UUID, worker_id: str | None, **fields: Any
) -> bool:
    """Apply `fields`; when `worker_id` is given, only while that worker holds the lease."""
    unknown = set(fields) - _EVENT_UPDATABLE
    if unknown:
        raise ValueError(f"not updatable: {sorted(unknown)}")
    assignments = ", ".join(f"{name} = :{name}" for name in fields)
    params = {**fields, "id": str(event_id)}
    # Column names come only from the allow-list above; values are bound parameters.
    sql = f"UPDATE certificate_ledger_events SET {assignments} WHERE id = CAST(:id AS uuid)"  # noqa: S608
    if worker_id is not None:
        sql += " AND locked_by = :worker"
        params["worker"] = worker_id
    result = await session.execute(text(sql), params)
    return (result.rowcount or 0) == 1  # type: ignore[attr-defined]


# ---------------------------------------------------------------------------
# Attempt log (shared M7 table, certificate side)
# ---------------------------------------------------------------------------
async def abandon_open_attempts(session: AsyncSession, event_id: UUID) -> int:
    result = await session.execute(
        text(
            """
            UPDATE blockchain_transactions
               SET finished_at = clock_timestamp(), outcome = 'ABANDONED'
             WHERE certificate_event_id = CAST(:e AS uuid) AND finished_at IS NULL
            """
        ),
        {"e": str(event_id)},
    )
    return result.rowcount or 0  # type: ignore[attr-defined]


async def insert_attempt(
    session: AsyncSession,
    *,
    event: LedgerEventRow,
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
                    (certificate_event_id, attempt_no, operation, channel_name, chaincode_name,
                     chaincode_function, worker_id, correlation_id)
                VALUES (CAST(:e AS uuid), :attempt, :operation, :channel, :chaincode,
                        :function, :worker, :correlation)
                RETURNING id
                """
            ),
            {
                "e": str(event.id),
                "attempt": attempt_no,
                "operation": operation,
                "channel": event.channel_name,
                "chaincode": event.chaincode_name,
                "function": function,
                "worker": worker_id,
                "correlation": correlation_id,
            },
        )
    ).scalar_one()


async def list_attempts(session: AsyncSession, event_id: UUID) -> list[AttemptRow]:
    rows = await session.execute(
        text(
            """
            SELECT attempt_no, operation, worker_id, started_at, finished_at, outcome,
                   fabric_tx_id, block_number, error_class, error_submitted
              FROM blockchain_transactions
             WHERE certificate_event_id = CAST(:e AS uuid)
             ORDER BY started_at, attempt_no, operation
            """
        ),
        {"e": str(event_id)},
    )
    return [AttemptRow(**{n: getattr(r, n) for n in AttemptRow.__slots__}) for r in rows]


# ---------------------------------------------------------------------------
# History and public verification log
# ---------------------------------------------------------------------------
async def add_history(
    session: AsyncSession,
    certificate_id: UUID,
    event_type: str,
    actor_subject: str,
    correlation_id: str | None,
    details: dict[str, Any] | None = None,
) -> None:
    await session.execute(
        text(
            """
            INSERT INTO certificate_events (certificate_id, event_type, actor_subject,
                                            correlation_id, details)
            VALUES (CAST(:c AS uuid), :t, :a, :corr, CAST(:d AS jsonb))
            """
        ),
        {
            "c": str(certificate_id),
            "t": event_type,
            "a": actor_subject,
            "corr": correlation_id,
            "d": json.dumps(details or {}, sort_keys=True, default=str),
        },
    )


async def list_history(session: AsyncSession, certificate_id: UUID) -> list[HistoryRow]:
    rows = await session.execute(
        text(
            """
            SELECT id, event_type, occurred_at, actor_subject, details
              FROM certificate_events
             WHERE certificate_id = CAST(:c AS uuid)
             ORDER BY occurred_at, id
            """
        ),
        {"c": str(certificate_id)},
    )
    return [
        HistoryRow(
            id=r.id,
            event_type=r.event_type,
            occurred_at=r.occurred_at,
            actor_subject=r.actor_subject,
            details=r.details if isinstance(r.details, dict) else json.loads(r.details or "{}"),
        )
        for r in rows
    ]


async def insert_verification_log(
    session: AsyncSession,
    *,
    lookup_type: str,
    lookup_hash: str,
    client_hash: str,
    certificate_id: UUID | None,
    public_result: str,
    internal_result: str | None,
    correlation_id: str | None,
) -> None:
    await session.execute(
        text(
            """
            INSERT INTO certificate_verifications
                (lookup_type, lookup_hash, client_hash, certificate_id, public_result,
                 internal_result, correlation_id)
            VALUES (:t, :lh, :ch, CAST(:c AS uuid), :pr, :ir, :corr)
            """
        ),
        {
            "t": lookup_type,
            "lh": lookup_hash,
            "ch": client_hash,
            "c": str(certificate_id) if certificate_id else None,
            "pr": public_result,
            "ir": internal_result,
            "corr": correlation_id,
        },
    )
