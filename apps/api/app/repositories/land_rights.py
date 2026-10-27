"""PR2-M2 landholding groups and the land-rights register: SQL only.

Every list and search filters by the caller's jurisdiction IN SQL (`scope_sql`), never
after fetching. Values are always bound; the only formatted fragments are the static
scope predicates built from column names. Callers own the transaction.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.authz.context import ScopeSet, scope_sql


# ---------------------------------------------------------------------------
# Rows
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class ClassificationRow:
    code: str
    label: str
    applies_to_parcels: bool
    applies_to_groups: bool
    legal_effect_note: str
    is_active: bool


@dataclass(frozen=True, slots=True)
class RightTypeRow:
    code: str
    label: str
    category: str
    holder_rule: str
    is_restriction: bool
    allows_share: bool
    is_pr1_mirror: bool
    is_placeholder: bool
    legal_effect_note: str
    is_active: bool


@dataclass(frozen=True, slots=True)
class GroupRow:
    id: UUID
    group_ref: str
    name: str
    classification_code: str
    district_id: UUID
    district_code: str
    community_id: UUID | None
    community_code: str | None
    administrative_area_id: UUID | None
    status: str
    evidence_reference: str | None
    evidence_note: str | None
    created_by_subject: str
    created_at: datetime
    active_members: int
    active_representatives: int


@dataclass(frozen=True, slots=True)
class PartyRow:
    """A member or a representative (the two tables share their shape)."""

    id: UUID
    group_id: UUID
    person_id: UUID
    display_name: str
    category: str
    start_date: date
    end_date: date | None
    status: str
    evidence_reference: str | None
    note: str | None
    created_by_subject: str
    created_at: datetime
    ended_at: datetime | None
    ended_by_subject: str | None
    end_reason: str | None


@dataclass(frozen=True, slots=True)
class ConsentRow:
    id: UUID
    group_id: UUID
    subject_kind: str
    land_right_id: UUID | None
    right_ref: str | None
    parcel_id: UUID | None
    parcel_ref: str | None
    subject_reference: str | None
    respondent_kind: str
    member_id: UUID | None
    representative_id: UUID | None
    respondent_name: str
    response: str
    responded_on: date
    evidence_reference: str | None
    note: str | None
    recorded_by_subject: str
    recorded_at: datetime


@dataclass(frozen=True, slots=True)
class RightRow:
    id: UUID
    right_ref: str
    parcel_id: UUID
    parcel_ref: str
    right_type_code: str
    right_type_label: str
    category: str
    is_restriction: bool
    holder_type: str | None
    person_id: UUID | None
    institution_id: UUID | None
    landholding_group_id: UUID | None
    holder_name: str | None
    holder_ref: str | None
    status: str
    effective_from: date
    effective_to: date | None
    share_numerator: int | None
    share_denominator: int | None
    pr1_interest_type: str | None
    source_ownership_interest_id: UUID | None
    origin: str
    source_instrument_reference: str | None
    note: str | None
    created_by_subject: str
    created_at: datetime
    ended_at: datetime | None
    ended_by_subject: str | None
    end_reason: str | None
    district_id: UUID | None
    community_id: UUID | None
    administrative_area_id: UUID | None
    basis: str | None
    source_authority: str | None
    source_reference: str | None
    affected_right_id: UUID | None
    affected_right_ref: str | None
    expires_on: date | None
    enforcement: str | None


@dataclass(frozen=True, slots=True)
class EventRow:
    id: UUID
    land_right_id: UUID
    event_type: str
    effective_on: date
    occurred_at: datetime
    recorded_at: datetime
    recorded_by_subject: str
    origin: str
    reason: str | None


@dataclass(frozen=True, slots=True)
class ParcelRow:
    id: UUID
    parcel_ref: str
    status: str
    district_id: UUID | None
    district_code: str | None
    community_id: UUID | None
    administrative_area_id: UUID | None


@dataclass(frozen=True, slots=True)
class ParcelClassificationRow:
    id: UUID
    classification_code: str
    label: str
    status: str
    basis_note: str
    created_by_subject: str
    created_at: datetime
    ended_at: datetime | None
    ended_by_subject: str | None
    end_reason: str | None


@dataclass(frozen=True, slots=True)
class PersonOption:
    id: UUID
    display_name: str


def _row(cls: type, row: Any) -> Any:
    return cls(**dict(row._mapping))


# ---------------------------------------------------------------------------
# Reference data
# ---------------------------------------------------------------------------
async def list_classifications(session: AsyncSession) -> list[ClassificationRow]:
    result = await session.execute(
        text(
            "SELECT code, label, applies_to_parcels, applies_to_groups, legal_effect_note, "
            "is_active FROM landholding_classifications ORDER BY sort_order, code"
        )
    )
    return [_row(ClassificationRow, r) for r in result]


async def get_classification(session: AsyncSession, code: str) -> ClassificationRow | None:
    row = (
        await session.execute(
            text(
                "SELECT code, label, applies_to_parcels, applies_to_groups, legal_effect_note, "
                "is_active FROM landholding_classifications WHERE code = :c"
            ),
            {"c": code},
        )
    ).one_or_none()
    return None if row is None else _row(ClassificationRow, row)


_RIGHT_TYPE_COLUMNS = (
    "code, label, category, holder_rule, is_restriction, allows_share, is_pr1_mirror, "
    "is_placeholder, legal_effect_note, is_active"
)


async def list_right_types(session: AsyncSession) -> list[RightTypeRow]:
    result = await session.execute(
        text(f"SELECT {_RIGHT_TYPE_COLUMNS} FROM right_types ORDER BY sort_order, code")  # noqa: S608
    )
    return [_row(RightTypeRow, r) for r in result]


async def get_right_type(session: AsyncSession, code: str) -> RightTypeRow | None:
    row = (
        await session.execute(
            text(f"SELECT {_RIGHT_TYPE_COLUMNS} FROM right_types WHERE code = :c"),  # noqa: S608
            {"c": code},
        )
    ).one_or_none()
    return None if row is None else _row(RightTypeRow, row)


# ---------------------------------------------------------------------------
# Groups
# ---------------------------------------------------------------------------
_GROUP_SELECT = """
SELECT g.id, g.group_ref, g.name, g.classification_code, g.district_id,
       d.code AS district_code, g.community_id, gc.code AS community_code,
       gc.administrative_area_id, g.status, g.evidence_reference, g.evidence_note,
       g.created_by_subject, g.created_at,
       (SELECT count(*) FROM landholding_group_members m
         WHERE m.group_id = g.id AND m.status = 'ACTIVE') AS active_members,
       (SELECT count(*) FROM landholding_group_representatives x
         WHERE x.group_id = g.id AND x.status = 'ACTIVE') AS active_representatives
  FROM landholding_groups g
  JOIN districts d ON d.id = g.district_id
  LEFT JOIN communities gc ON gc.id = g.community_id
"""
_GROUP_SCOPE = scope_sql("g.district_id", "g.community_id", "gc.administrative_area_id")


async def list_groups(
    session: AsyncSession,
    scope: ScopeSet,
    *,
    query: str | None,
    status: str | None,
    classification: str | None,
    page: int,
    page_size: int,
) -> tuple[list[GroupRow], int]:
    """Groups inside `scope`, filtered and counted in SQL (an empty scope matches none)."""
    where = [_GROUP_SCOPE]
    params: dict[str, Any] = {**scope.sql_params()}
    if query:
        where.append("(g.name ILIKE :q ESCAPE '\\' OR g.group_ref ILIKE :q ESCAPE '\\')")
        params["q"] = (
            "%" + query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        )
    if status:
        where.append("g.status = :status")
        params["status"] = status
    if classification:
        where.append("g.classification_code = :classification")
        params["classification"] = classification
    clause = " AND ".join(where)
    total = int(
        (
            await session.execute(
                text(
                    "SELECT count(*) FROM landholding_groups g "  # noqa: S608 - static fragments
                    "LEFT JOIN communities gc ON gc.id = g.community_id WHERE " + clause
                ),
                params,
            )
        ).scalar()
        or 0
    )
    result = await session.execute(
        text(
            _GROUP_SELECT
            + " WHERE "
            + clause
            + " ORDER BY g.created_at DESC, g.id LIMIT :limit OFFSET :offset"
        ),
        {**params, "limit": page_size, "offset": (page - 1) * page_size},
    )
    return [_row(GroupRow, r) for r in result], total


async def get_group(
    session: AsyncSession, group_id: UUID, *, for_update: bool = False
) -> GroupRow | None:
    if for_update:
        await session.execute(
            text("SELECT 1 FROM landholding_groups WHERE id = :g FOR UPDATE"), {"g": group_id}
        )
    row = (
        await session.execute(text(_GROUP_SELECT + " WHERE g.id = :g"), {"g": group_id})
    ).one_or_none()
    return None if row is None else _row(GroupRow, row)


async def insert_group(
    session: AsyncSession,
    *,
    name: str,
    classification_code: str,
    district_id: UUID,
    community_id: UUID | None,
    evidence_reference: str | None,
    evidence_note: str | None,
    actor_subject: str,
) -> UUID:
    return (
        await session.execute(
            text(
                """
                INSERT INTO landholding_groups (name, classification_code, district_id,
                    community_id, evidence_reference, evidence_note, created_by_subject)
                VALUES (:name, :code, :district, :community, :evidence, :note, :actor)
                RETURNING id
                """
            ),
            {
                "name": name,
                "code": classification_code,
                "district": district_id,
                "community": community_id,
                "evidence": evidence_reference,
                "note": evidence_note,
                "actor": actor_subject,
            },
        )
    ).scalar_one()


async def community_district(session: AsyncSession, community_id: UUID) -> UUID | None:
    value = (
        await session.execute(
            text("SELECT district_id FROM communities WHERE id = :c"), {"c": community_id}
        )
    ).scalar()
    return value


async def community_area(session: AsyncSession, community_id: UUID) -> UUID | None:
    return (
        await session.execute(
            text("SELECT administrative_area_id FROM communities WHERE id = :c"),
            {"c": community_id},
        )
    ).scalar()


async def district_exists(session: AsyncSession, district_id: UUID) -> bool:
    return bool(
        (
            await session.execute(
                text("SELECT EXISTS (SELECT 1 FROM districts WHERE id = :d)"), {"d": district_id}
            )
        ).scalar()
    )


# ---------------------------------------------------------------------------
# Members and representatives
# ---------------------------------------------------------------------------
_PARTY_TABLES = {
    "member": ("landholding_group_members", "member_category"),
    "representative": ("landholding_group_representatives", "representative_category"),
}


def _party_select(kind: str) -> str:
    table, category = _PARTY_TABLES[kind]
    return f"""
        SELECT x.id, x.group_id, x.person_id, p.display_name, x.{category} AS category,
               x.start_date, x.end_date, x.status, x.evidence_reference, x.note,
               x.created_by_subject, x.created_at, x.ended_at, x.ended_by_subject, x.end_reason
          FROM {table} x JOIN persons p ON p.id = x.person_id
    """  # noqa: S608 - table and column names come from the fixed map above


async def list_parties(session: AsyncSession, kind: str, group_id: UUID) -> list[PartyRow]:
    result = await session.execute(
        text(_party_select(kind) + " WHERE x.group_id = :g ORDER BY x.created_at, x.id"),
        {"g": group_id},
    )
    return [_row(PartyRow, r) for r in result]


async def get_party(
    session: AsyncSession, kind: str, group_id: UUID, party_id: UUID, *, for_update: bool = False
) -> PartyRow | None:
    table, _ = _PARTY_TABLES[kind]
    if for_update:
        await session.execute(
            text(f"SELECT 1 FROM {table} WHERE id = :i AND group_id = :g FOR UPDATE"),  # noqa: S608
            {"i": party_id, "g": group_id},
        )
    row = (
        await session.execute(
            text(_party_select(kind) + " WHERE x.id = :i AND x.group_id = :g"),
            {"i": party_id, "g": group_id},
        )
    ).one_or_none()
    return None if row is None else _row(PartyRow, row)


async def insert_party(
    session: AsyncSession,
    kind: str,
    *,
    group_id: UUID,
    person_id: UUID,
    category: str,
    start_date: date,
    evidence_reference: str | None,
    note: str | None,
    actor_subject: str,
) -> UUID:
    table, column = _PARTY_TABLES[kind]
    return (
        await session.execute(
            text(
                f"INSERT INTO {table} (group_id, person_id, {column}, start_date, "  # noqa: S608
                "evidence_reference, note, created_by_subject) "
                "VALUES (:g, :p, :c, :start, :evidence, :note, :actor) RETURNING id"
            ),
            {
                "g": group_id,
                "p": person_id,
                "c": category,
                "start": start_date,
                "evidence": evidence_reference,
                "note": note,
                "actor": actor_subject,
            },
        )
    ).scalar_one()


async def end_party(
    session: AsyncSession,
    kind: str,
    party_id: UUID,
    *,
    end_date: date,
    actor_subject: str,
    reason: str,
) -> None:
    table, _ = _PARTY_TABLES[kind]
    await session.execute(
        text(
            f"UPDATE {table} SET status = 'ENDED', end_date = :end, ended_at = clock_timestamp(), "  # noqa: S608
            "ended_by_subject = :actor, end_reason = :reason WHERE id = :i AND status = 'ACTIVE'"
        ),
        {"i": party_id, "end": end_date, "actor": actor_subject, "reason": reason},
    )


async def person_name(session: AsyncSession, person_id: UUID) -> str | None:
    return (
        await session.execute(
            text("SELECT display_name FROM persons WHERE id = :p"), {"p": person_id}
        )
    ).scalar()


async def institution_name(session: AsyncSession, institution_id: UUID) -> str | None:
    return (
        await session.execute(
            text("SELECT name FROM institutions WHERE id = :i"), {"i": institution_id}
        )
    ).scalar()


# ---------------------------------------------------------------------------
# Consent evidence
# ---------------------------------------------------------------------------
async def list_consents(session: AsyncSession, group_id: UUID) -> list[ConsentRow]:
    result = await session.execute(
        text(
            """
            SELECT k.id, k.group_id, k.subject_kind, k.land_right_id, r.right_ref,
                   k.parcel_id, p.parcel_ref, k.subject_reference, k.respondent_kind,
                   k.member_id, k.representative_id,
                   COALESCE(mp.display_name, rp.display_name) AS respondent_name,
                   k.response, k.responded_on, k.evidence_reference, k.note,
                   k.recorded_by_subject, k.recorded_at
              FROM group_consent_records k
              LEFT JOIN land_rights r ON r.id = k.land_right_id
              LEFT JOIN parcels p ON p.id = k.parcel_id
              LEFT JOIN landholding_group_members m ON m.id = k.member_id
              LEFT JOIN persons mp ON mp.id = m.person_id
              LEFT JOIN landholding_group_representatives x ON x.id = k.representative_id
              LEFT JOIN persons rp ON rp.id = x.person_id
             WHERE k.group_id = :g
             ORDER BY k.recorded_at, k.id
            """
        ),
        {"g": group_id},
    )
    return [_row(ConsentRow, r) for r in result]


async def insert_consent(session: AsyncSession, **values: Any) -> UUID:
    return (
        await session.execute(
            text(
                """
                INSERT INTO group_consent_records (group_id, subject_kind, land_right_id,
                    parcel_id, subject_reference, respondent_kind, member_id, representative_id,
                    response, responded_on, evidence_reference, note, recorded_by_subject)
                VALUES (:group_id, :subject_kind, :land_right_id, :parcel_id, :subject_reference,
                        :respondent_kind, :member_id, :representative_id, :response,
                        :responded_on, :evidence_reference, :note, :actor_subject)
                RETURNING id
                """
            ),
            values,
        )
    ).scalar_one()


# ---------------------------------------------------------------------------
# Parcels, rights, events
# ---------------------------------------------------------------------------
async def get_parcel(
    session: AsyncSession, parcel_id: UUID, *, for_update: bool = False
) -> ParcelRow | None:
    if for_update:
        await session.execute(
            text("SELECT 1 FROM parcels WHERE id = :p FOR UPDATE"), {"p": parcel_id}
        )
    row = (
        await session.execute(
            text(
                """
                SELECT p.id, p.parcel_ref, p.status, p.district_id, d.code AS district_code,
                       p.community_id, c.administrative_area_id
                  FROM parcels p
                  LEFT JOIN districts d ON d.id = p.district_id
                  LEFT JOIN communities c ON c.id = p.community_id
                 WHERE p.id = :p
                """
            ),
            {"p": parcel_id},
        )
    ).one_or_none()
    return None if row is None else _row(ParcelRow, row)


_RIGHT_SELECT = """
SELECT r.id, r.right_ref, r.parcel_id, p.parcel_ref, r.right_type_code,
       t.label AS right_type_label, t.category, t.is_restriction, r.holder_type,
       r.person_id, r.institution_id, r.landholding_group_id,
       COALESCE(hp.display_name, hi.name, hg.name) AS holder_name,
       COALESCE(hi.code, hg.group_ref) AS holder_ref,
       r.status, r.effective_from, r.effective_to, r.share_numerator, r.share_denominator,
       r.pr1_interest_type, r.source_ownership_interest_id, r.origin,
       r.source_instrument_reference, r.note, r.created_by_subject, r.created_at, r.ended_at,
       r.ended_by_subject, r.end_reason, p.district_id, p.community_id,
       pc.administrative_area_id,
       d.basis, d.source_authority, d.source_reference, d.affected_right_id,
       ar.right_ref AS affected_right_ref, d.expires_on, d.enforcement
  FROM land_rights r
  JOIN right_types t ON t.code = r.right_type_code
  JOIN parcels p ON p.id = r.parcel_id
  LEFT JOIN communities pc ON pc.id = p.community_id
  LEFT JOIN persons hp ON hp.id = r.person_id
  LEFT JOIN institutions hi ON hi.id = r.institution_id
  LEFT JOIN landholding_groups hg ON hg.id = r.landholding_group_id
  LEFT JOIN restriction_details d ON d.land_right_id = r.id
  LEFT JOIN land_rights ar ON ar.id = d.affected_right_id
"""
_RIGHT_SCOPE = scope_sql("p.district_id", "p.community_id", "pc.administrative_area_id")


async def parcel_rights(
    session: AsyncSession, parcel_id: UUID, *, rights: bool, restrictions: bool
) -> list[RightRow]:
    """All rights of a parcel (every status). The caller decides which kinds it may see."""
    if not (rights or restrictions):
        return []
    kinds = []
    if rights:
        kinds.append("NOT t.is_restriction")
    if restrictions:
        kinds.append("t.is_restriction")
    result = await session.execute(
        text(
            _RIGHT_SELECT
            + " WHERE r.parcel_id = :p AND ("
            + " OR ".join(kinds)
            + ")"
            + " ORDER BY t.is_restriction, (r.status = 'ACTIVE') DESC, r.created_at, r.id"
        ),
        {"p": parcel_id},
    )
    return [_row(RightRow, r) for r in result]


async def group_rights(session: AsyncSession, group_id: UUID, scope: ScopeSet) -> list[RightRow]:
    """Rights held by a group, limited IN SQL to parcels inside `scope`."""
    result = await session.execute(
        text(
            _RIGHT_SELECT
            + " WHERE r.landholding_group_id = :g AND NOT t.is_restriction AND "
            + _RIGHT_SCOPE
            + " ORDER BY r.created_at, r.id"
        ),
        {"g": group_id, **scope.sql_params()},
    )
    return [_row(RightRow, r) for r in result]


async def get_right(
    session: AsyncSession, right_id: UUID, *, for_update: bool = False
) -> RightRow | None:
    if for_update:
        await session.execute(
            text("SELECT 1 FROM land_rights WHERE id = :r FOR UPDATE"), {"r": right_id}
        )
    row = (
        await session.execute(text(_RIGHT_SELECT + " WHERE r.id = :r"), {"r": right_id})
    ).one_or_none()
    return None if row is None else _row(RightRow, row)


async def right_events(session: AsyncSession, right_ids: list[UUID]) -> list[EventRow]:
    if not right_ids:
        return []
    result = await session.execute(
        text(
            """
            SELECT id, land_right_id, event_type, effective_on, occurred_at, recorded_at,
                   recorded_by_subject, origin, reason
              FROM land_right_events
             WHERE land_right_id = ANY(CAST(:ids AS uuid[]))
             ORDER BY recorded_at, id
            """
        ),
        {"ids": [str(i) for i in right_ids]},
    )
    return [_row(EventRow, r) for r in result]


async def insert_right(
    session: AsyncSession,
    *,
    parcel_id: UUID,
    right_type_code: str,
    holder_type: str | None,
    person_id: UUID | None,
    institution_id: UUID | None,
    landholding_group_id: UUID | None,
    effective_from: date,
    share_numerator: int | None,
    share_denominator: int | None,
    source_instrument_reference: str | None,
    note: str | None,
    actor_subject: str,
) -> UUID:
    return (
        await session.execute(
            text(
                """
                INSERT INTO land_rights (parcel_id, right_type_code, holder_type, person_id,
                    institution_id, landholding_group_id, effective_from, share_numerator,
                    share_denominator, origin, source_instrument_reference, note,
                    created_by_subject)
                VALUES (:parcel, :type, :holder_type, :person, :institution, :grp, :start,
                        :num, :den, 'RIGHTS_REGISTER', :instrument, :note, :actor)
                RETURNING id
                """
            ),
            {
                "parcel": parcel_id,
                "type": right_type_code,
                "holder_type": holder_type,
                "person": person_id,
                "institution": institution_id,
                "grp": landholding_group_id,
                "start": effective_from,
                "num": share_numerator,
                "den": share_denominator,
                "instrument": source_instrument_reference,
                "note": note,
                "actor": actor_subject,
            },
        )
    ).scalar_one()


async def insert_restriction_details(
    session: AsyncSession,
    *,
    right_id: UUID,
    parcel_id: UUID,
    basis: str,
    source_authority: str,
    source_reference: str,
    affected_right_id: UUID | None,
    expires_on: date | None,
) -> None:
    await session.execute(
        text(
            """
            INSERT INTO restriction_details (land_right_id, parcel_id, basis, source_authority,
                source_reference, affected_right_id, expires_on)
            VALUES (:r, :p, :basis, :authority, :reference, :affected, :expires)
            """
        ),
        {
            "r": right_id,
            "p": parcel_id,
            "basis": basis,
            "authority": source_authority,
            "reference": source_reference,
            "affected": affected_right_id,
            "expires": expires_on,
        },
    )


async def end_right(
    session: AsyncSession,
    right_id: UUID,
    *,
    status: str,
    effective_to: date,
    actor_subject: str,
    reason: str,
) -> None:
    await session.execute(
        text(
            "UPDATE land_rights SET status = :status, effective_to = :end, "
            "ended_at = clock_timestamp(), ended_by_subject = :actor, end_reason = :reason "
            "WHERE id = :r AND status = 'ACTIVE'"
        ),
        {
            "r": right_id,
            "status": status,
            "end": effective_to,
            "actor": actor_subject,
            "reason": reason,
        },
    )


# ---------------------------------------------------------------------------
# Parcel landholding classification
# ---------------------------------------------------------------------------
async def parcel_classifications(
    session: AsyncSession, parcel_id: UUID
) -> list[ParcelClassificationRow]:
    result = await session.execute(
        text(
            """
            SELECT x.id, x.classification_code, c.label, x.status, x.basis_note,
                   x.created_by_subject, x.created_at, x.ended_at, x.ended_by_subject,
                   x.end_reason
              FROM parcel_landholding_classifications x
              JOIN landholding_classifications c ON c.code = x.classification_code
             WHERE x.parcel_id = :p
             ORDER BY x.created_at, x.id
            """
        ),
        {"p": parcel_id},
    )
    return [_row(ParcelClassificationRow, r) for r in result]


async def end_active_parcel_classification(
    session: AsyncSession, parcel_id: UUID, *, actor_subject: str, reason: str
) -> UUID | None:
    return (
        await session.execute(
            text(
                "UPDATE parcel_landholding_classifications SET status = 'ENDED', "
                "ended_at = clock_timestamp(), ended_by_subject = :actor, end_reason = :reason "
                "WHERE parcel_id = :p AND status = 'ACTIVE' RETURNING id"
            ),
            {"p": parcel_id, "actor": actor_subject, "reason": reason},
        )
    ).scalar()


async def insert_parcel_classification(
    session: AsyncSession,
    *,
    parcel_id: UUID,
    classification_code: str,
    basis_note: str,
    actor_subject: str,
) -> UUID:
    return (
        await session.execute(
            text(
                "INSERT INTO parcel_landholding_classifications (parcel_id, classification_code, "
                "basis_note, created_by_subject) VALUES (:p, :c, :note, :actor) RETURNING id"
            ),
            {"p": parcel_id, "c": classification_code, "note": basis_note, "actor": actor_subject},
        )
    ).scalar_one()


_PARCEL_LOOKUP_SCOPE = scope_sql("p.district_id", "p.community_id", "c.administrative_area_id")


async def find_parcel_in_scope(
    session: AsyncSession, parcel_ref: str, scope: ScopeSet
) -> ParcelRow | None:
    """A parcel by reference, only if it lies inside `scope` (else None, like not found)."""
    row = (
        await session.execute(
            text(
                f"""
                SELECT p.id, p.parcel_ref, p.status, p.district_id, d.code AS district_code,
                       p.community_id, c.administrative_area_id
                  FROM parcels p
                  LEFT JOIN districts d ON d.id = p.district_id
                  LEFT JOIN communities c ON c.id = p.community_id
                 WHERE p.parcel_ref = :ref AND {_PARCEL_LOOKUP_SCOPE}
                """  # noqa: S608 - static scope fragment; values are bound
            ),
            {"ref": parcel_ref, **scope.sql_params()},
        )
    ).one_or_none()
    return None if row is None else _row(ParcelRow, row)


# ---------------------------------------------------------------------------
# Person search (jurisdiction-scoped; ids and display names only)
# ---------------------------------------------------------------------------
_PERSON_PARCEL_SCOPE = scope_sql("x.district_id", "x.community_id", "xc.administrative_area_id")
_PERSON_APPLICATION_SCOPE = scope_sql(
    "a.district_id", "a.community_id", "ac.administrative_area_id"
)
_PERSON_GROUP_SCOPE = scope_sql("g.district_id", "g.community_id", "gc.administrative_area_id")


async def search_persons(
    session: AsyncSession, scope: ScopeSet, *, query: str, limit: int
) -> list[PersonOption]:
    """Synthetic persons linked to a record inside `scope`: a parcel interest, a submitted
    application or a group membership. A person with no in-scope link is not returned."""
    escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    result = await session.execute(
        text(
            f"""
            SELECT p.id, p.display_name FROM persons p
             WHERE p.display_name ILIKE :q ESCAPE '\\'
               AND (
                 EXISTS (SELECT 1 FROM ownership_interests o
                           JOIN parcels x ON x.id = o.parcel_id
                           LEFT JOIN communities xc ON xc.id = x.community_id
                          WHERE o.person_id = p.id AND {_PERSON_PARCEL_SCOPE})
                 OR EXISTS (SELECT 1 FROM registration_applications a
                              LEFT JOIN communities ac ON ac.id = a.community_id
                             WHERE a.applicant_person_id = p.id
                               AND a.status NOT IN ('DRAFT', 'READY_FOR_SUBMISSION')
                               AND {_PERSON_APPLICATION_SCOPE})
                 OR EXISTS (SELECT 1 FROM landholding_group_members m
                              JOIN landholding_groups g ON g.id = m.group_id
                              LEFT JOIN communities gc ON gc.id = g.community_id
                             WHERE m.person_id = p.id AND {_PERSON_GROUP_SCOPE}))
             ORDER BY p.display_name, p.id
             LIMIT :limit
            """  # noqa: S608 - static scope fragments; values are bound
        ),
        {"q": f"%{escaped}%", "limit": limit, **scope.sql_params()},
    )
    return [_row(PersonOption, r) for r in result]
