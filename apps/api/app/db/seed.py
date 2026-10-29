"""Synthetic PR1-M3 development seed.

    python -m app.db.seed

EVERYTHING HERE IS SYNTHETIC. District names are real (Western Area Urban and
Western Area Rural, the approved PR1 geography), but every boundary, community,
parcel, survey, person and institution is invented. None corresponds to a
registered parcel or a real person, and none has legal effect.

Refuses to run unless the target database carries the prototype marker created
at initialisation, and the API is configured in prototype mode.

Idempotent: reference geography is upserted by code, and the parcel / survey /
ownership fixtures are inserted once (keyed on parcel reference SL-WAU-900001).

Fixtures (cell = 0.0003 degrees, roughly 33 m at 8.4 N):
  SL-WAU-900001..900004  2x2 block: edge- and corner-touching neighbours
  SL-WAU-900005          isolated
  SL-WAR-900006/900007   Western Area Rural, not touching each other
Surveys (drafts, never the register):
  duplicate-of-900006    exact copy of SL-WAR-900006            -> DUPLICATE
  overlaps-900002        half-cell offset into SL-WAU-900002     -> OVERLAP
  touches-900007         shares an edge with SL-WAR-900007       -> TOUCHING
Ownership: sole (900001), in-common halves (900002), institutional (900003),
and a closed-then-current history (900004).

PR1-M4 adds one synthetic draft (APP-2026-990001). PR1-M6 adds six officer
review cases APP-2026-996001..996006 (see `_seed_m6_cases_if_available`),
including one PROTOTYPE registered parcel SL-WAU-996005 (ledger NOT_ANCHORED).
Each set is keyed on its own sentinel reference and inserted once.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from collections.abc import Awaitable, Callable
from datetime import UTC, date, datetime

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.gis.crs import MeasurementCrs, resolve_measurement_crs

SEED_SUBJECT = "seed:synthetic"
SEED_SURVEYOR = "seed:synthetic-surveyor"
CELL = 0.0003


def square(lon: float, lat: float, size: float = CELL) -> list[list[float]]:
    """Closed counter-clockwise ring of a square with its SW corner at (lon, lat)."""
    return [
        [round(lon, 7), round(lat, 7)],
        [round(lon + size, 7), round(lat, 7)],
        [round(lon + size, 7), round(lat + size, 7)],
        [round(lon, 7), round(lat + size, 7)],
        [round(lon, 7), round(lat, 7)],
    ]


def polygon(ring: list[list[float]]) -> str:
    return json.dumps({"type": "Polygon", "coordinates": [ring]})


def multipolygon(ring: list[list[float]]) -> str:
    return json.dumps({"type": "MultiPolygon", "coordinates": [[ring]]})


def rectangle(min_lon: float, min_lat: float, max_lon: float, max_lat: float) -> list[list[float]]:
    return [
        [min_lon, min_lat],
        [max_lon, min_lat],
        [max_lon, max_lat],
        [min_lon, max_lat],
        [min_lon, min_lat],
    ]


WAU_ORIGIN = (-13.2400, 8.4600)
WAR_ORIGIN = (-13.1000, 8.3000)

DISTRICTS = (
    # code, name, synthetic boundary (NOT authoritative administrative geometry)
    ("WAU", "Western Area Urban", rectangle(-13.30, 8.38, -13.15, 8.50)),
    ("WAR", "Western Area Rural", rectangle(-13.30, 8.15, -12.95, 8.38)),
)

COMMUNITIES = (
    # district, code, name, centroid
    ("WAU", "SYN-WAU-01", "Synthetic Community WAU-01", (-13.2395, 8.4605)),
    ("WAU", "SYN-WAU-02", "Synthetic Community WAU-02", (-13.2300, 8.4700)),
    ("WAU", "SYN-WAU-03", "Synthetic Community WAU-03", (-13.2000, 8.4400)),
    ("WAR", "SYN-WAR-01", "Synthetic Community WAR-01", (-13.0995, 8.3005)),
    ("WAR", "SYN-WAR-02", "Synthetic Community WAR-02", (-13.0500, 8.2500)),
)


def _parcels() -> list[tuple[str, str, str, list[list[float]], str]]:
    x, y = WAU_ORIGIN
    rx, ry = WAR_ORIGIN
    return [
        ("SL-WAU-900001", "WAU", "SYN-WAU-01", square(x, y), "RESIDENTIAL"),
        ("SL-WAU-900002", "WAU", "SYN-WAU-01", square(x + CELL, y), "RESIDENTIAL"),
        ("SL-WAU-900003", "WAU", "SYN-WAU-01", square(x, y + CELL), "INSTITUTIONAL"),
        ("SL-WAU-900004", "WAU", "SYN-WAU-01", square(x + CELL, y + CELL), "RESIDENTIAL"),
        ("SL-WAU-900005", "WAU", "SYN-WAU-02", square(-13.2300, 8.4700), "COMMERCIAL"),
        ("SL-WAR-900006", "WAR", "SYN-WAR-01", square(rx, ry), "AGRICULTURAL"),
        ("SL-WAR-900007", "WAR", "SYN-WAR-01", square(rx + 2 * CELL, ry), "RESIDENTIAL"),
    ]


def _survey_drafts() -> list[tuple[str, str, list[list[float]]]]:
    x, y = WAU_ORIGIN
    rx, ry = WAR_ORIGIN
    return [
        ("duplicate-of-900006", "WAR", square(rx, ry)),
        ("overlaps-900002", "WAU", square(x + CELL + CELL / 2, y)),
        ("touches-900007", "WAR", square(rx + 3 * CELL, ry)),
    ]


async def assert_prototype_database(conn: AsyncConnection) -> None:
    marker = (await conn.execute(text("SELECT to_regclass('public.prototype_marker')"))).scalar()
    if marker is None:
        raise SystemExit("Refusing to seed: no prototype_marker table in this database.")
    flagged = (
        await conn.execute(text("SELECT is_prototype FROM prototype_marker WHERE id = 1"))
    ).scalar()
    if flagged is not True:
        raise SystemExit("Refusing to seed: the database is not flagged as a prototype.")


async def seed(conn: AsyncConnection, crs: MeasurementCrs) -> dict[str, int]:
    """Insert the synthetic fixtures. Caller owns the transaction."""
    counts = {
        "districts": 0,
        "communities": 0,
        "parcels": 0,
        "surveys": 0,
        "interests": 0,
        "applications": 0,
    }

    for code, name, ring in DISTRICTS:
        result = await conn.execute(
            text(
                """
                INSERT INTO districts (code, name, boundary, boundary_source)
                VALUES (:code, :name, ST_SetSRID(ST_GeomFromGeoJSON(CAST(:b AS text)), 4326), 'SYNTHETIC')
                ON CONFLICT (code) DO NOTHING
                """
            ),
            {"code": code, "name": name, "b": multipolygon(ring)},
        )
        counts["districts"] += result.rowcount or 0
        await conn.execute(
            text(
                """
                INSERT INTO administrative_areas (district_id, area_type, code, name, boundary_source)
                SELECT id, 'OTHER', :area_code, :area_name, 'SYNTHETIC' FROM districts WHERE code = :code
                ON CONFLICT (district_id, code) DO NOTHING
                """
            ),
            {
                "code": code,
                "area_code": f"SYN-{code}-A",
                "area_name": f"Synthetic sub-district area {code}-A (not a real chiefdom or ward)",
            },
        )

    for district, code, name, (lon, lat) in COMMUNITIES:
        result = await conn.execute(
            text(
                """
                INSERT INTO communities (district_id, administrative_area_id, code, name, centroid)
                SELECT d.id, a.id, :code, :name, ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)
                  FROM districts d
                  JOIN administrative_areas a ON a.district_id = d.id AND a.code = :area_code
                 WHERE d.code = :district
                ON CONFLICT (district_id, code) DO NOTHING
                """
            ),
            {
                "district": district,
                "area_code": f"SYN-{district}-A",
                "code": code,
                "name": name,
                "lon": lon,
                "lat": lat,
            },
        )
        counts["communities"] += result.rowcount or 0

    already = (
        await conn.execute(
            text("SELECT EXISTS (SELECT 1 FROM parcels WHERE parcel_ref = 'SL-WAU-900001')")
        )
    ).scalar()
    if already:
        await _seed_m4_draft_if_available(conn, counts)
        await _seed_m6_cases_if_available(conn, crs, counts)
        # PR2-M1: an already-seeded PR1 database still receives the organizations.
        await _seed_pr2_m1_organizations_if_available(conn, counts)
        return counts

    parcel_ids: dict[str, str] = {}
    for ref, district, community, ring, land_use in _parcels():
        parcel_ids[ref] = str(
            (
                await conn.execute(
                    text(
                        """
                        INSERT INTO parcels (parcel_ref, district_id, community_id, geometry,
                                             measurement_srid, land_use, data_origin, created_by_subject)
                        SELECT :ref, d.id, c.id, ST_Multi(ST_SetSRID(ST_GeomFromGeoJSON(CAST(:g AS text)), 4326)),
                               :msrid, :land_use, 'SYNTHETIC_SEED', :subject
                          FROM districts d
                          JOIN communities c ON c.district_id = d.id AND c.code = :community
                         WHERE d.code = :district
                        RETURNING id
                        """
                    ),
                    {
                        "ref": ref,
                        "g": polygon(ring),
                        "msrid": crs.measurement_srid,
                        "land_use": land_use,
                        "subject": SEED_SUBJECT,
                        "community": community,
                        "district": district,
                    },
                )
            ).scalar_one()
        )
        counts["parcels"] += 1

    persons = {}
    for label in ("01", "02", "03", "04", "05"):
        persons[label] = str(
            (
                await conn.execute(
                    text("INSERT INTO persons (display_name) VALUES (:n) RETURNING id"),
                    {"n": f"Synthetic Person {label}"},
                )
            ).scalar_one()
        )
    institution = str(
        (
            await conn.execute(
                text(
                    """
                    INSERT INTO institutions (code, name, institution_type)
                    VALUES ('SYN-INST-01', 'Synthetic Housing Cooperative (prototype)', 'COMMUNITY')
                    ON CONFLICT (code) DO UPDATE SET name = EXCLUDED.name
                    RETURNING id
                    """
                )
            )
        ).scalar_one()
    )

    async def interest(
        parcel: str,
        *,
        person: str | None = None,
        inst: str | None = None,
        kind: str = "FREEHOLD_SOLE",
        num: int = 1,
        den: int = 1,
        start: str = "2026-01-15",
    ) -> str:
        counts["interests"] += 1
        return str(
            (
                await conn.execute(
                    text(
                        """
                        INSERT INTO ownership_interests
                            (parcel_id, person_id, institution_id, interest_type, share_numerator,
                             share_denominator, start_date, source_event, created_by_subject)
                        VALUES (CAST(:parcel AS uuid), CAST(:person AS uuid), CAST(:inst AS uuid), :kind,
                                :num, :den, :start, 'SEED', :subject)
                        RETURNING id
                        """
                    ),
                    {
                        "parcel": parcel_ids[parcel],
                        "person": person,
                        "inst": inst,
                        "kind": kind,
                        "num": num,
                        "den": den,
                        "start": date.fromisoformat(start),
                        "subject": SEED_SUBJECT,
                    },
                )
            ).scalar_one()
        )

    await interest("SL-WAU-900001", person=persons["01"])
    await interest("SL-WAU-900002", person=persons["02"], kind="FREEHOLD_IN_COMMON", num=1, den=2)
    await interest("SL-WAU-900002", person=persons["03"], kind="FREEHOLD_IN_COMMON", num=1, den=2)
    await interest("SL-WAU-900003", inst=institution)
    earlier = await interest("SL-WAU-900004", person=persons["04"], start="2025-03-01")
    await conn.execute(
        text(
            "UPDATE ownership_interests SET is_current = false, end_date = :end_date, closed_by_subject = :subject "
            "WHERE id = CAST(:id AS uuid)"
        ),
        {"id": earlier, "end_date": date(2026, 2, 1), "subject": SEED_SUBJECT},
    )
    await interest("SL-WAU-900004", person=persons["05"], start="2026-02-01")

    captured_at = datetime(2026, 10, 1, 9, 0, tzinfo=UTC)
    for number, (label, district, ring) in enumerate(_survey_drafts(), start=1):
        application = (
            await conn.execute(
                text(
                    """
                    INSERT INTO registration_applications
                        (reference_no, applicant_person_id, district_id, status, created_by_subject)
                    SELECT :ref, CAST(:person AS uuid), d.id, 'DRAFT', :subject
                      FROM districts d WHERE d.code = :district
                    RETURNING id
                    """
                ),
                {
                    "ref": f"APP-2026-90000{number}",
                    "person": persons["01"],
                    "subject": SEED_SUBJECT,
                    "district": district,
                },
            )
        ).scalar_one()
        survey = (
            await conn.execute(
                text(
                    """
                    INSERT INTO surveys (registration_application_id, survey_purpose,
                                         assigned_surveyor_subject, assigned_by_subject,
                                         capture_method, notes)
                    VALUES (:app, 'NEW_REGISTRATION', :surveyor, :subject, 'SYNTHETIC', :notes)
                    RETURNING id
                    """
                ),
                {
                    "app": application,
                    "surveyor": SEED_SURVEYOR,
                    "subject": SEED_SUBJECT,
                    "notes": f"Synthetic seed survey: {label}",
                },
            )
        ).scalar_one()
        for sequence, (lon, lat) in enumerate(ring[:-1], start=1):
            await conn.execute(
                text(
                    """
                    INSERT INTO survey_points (survey_id, sequence, latitude, longitude,
                                               horizontal_accuracy_m, captured_at, source)
                    VALUES (:s, :seq, :lat, :lon, 3.5, :at, 'synthetic-seed')
                    """
                ),
                {"s": survey, "seq": sequence, "lat": lat, "lon": lon, "at": captured_at},
            )
        await conn.execute(
            text(
                """
                UPDATE surveys
                   SET draft_geometry = sl_survey_draft_polygon(id), status = 'IN_PROGRESS',
                       started_at = :at
                 WHERE id = :s
                """
            ),
            {"s": survey, "at": captured_at},
        )
        counts["surveys"] += 1

    await _seed_m4_draft_if_available(conn, counts)
    await _seed_m6_cases_if_available(conn, crs, counts)
    await _seed_pr2_m1_organizations_if_available(conn, counts)
    return counts


async def _seed_m4_draft_if_available(conn: AsyncConnection, counts: dict[str, int]) -> None:
    """Add one clearly synthetic M4 draft when the M4 schema is present.

    Kept separate from the M3 fixture marker so a M3-only scratch database can
    still run the original seed. No document object/metadata is seeded here:
    document lifecycle tests create their own opaque test objects.
    """
    present = (
        await conn.execute(text("SELECT to_regclass('public.citizen_profiles')"))
    ).scalar_one_or_none()
    if present is None:
        return
    exists = (
        await conn.execute(
            text(
                "SELECT EXISTS (SELECT 1 FROM registration_applications WHERE reference_no = 'APP-2026-990001')"
            )
        )
    ).scalar_one()
    if exists:
        return
    person = (
        await conn.execute(
            text(
                "SELECT id FROM persons WHERE display_name = 'Synthetic Person 01' ORDER BY id LIMIT 1"
            )
        )
    ).scalar_one_or_none()
    if person is None:
        return
    await conn.execute(
        text(
            """
            INSERT INTO citizen_profiles (keycloak_subject, person_id)
            VALUES ('seed:citizen-m4', CAST(:person AS uuid))
            ON CONFLICT (keycloak_subject) DO NOTHING
            """
        ),
        {"person": str(person)},
    )
    district = (
        await conn.execute(text("SELECT id FROM districts WHERE code = 'WAU'"))
    ).scalar_one()
    await conn.execute(
        text(
            """
            SELECT setval(
                'application_ref_seq',
                COALESCE(
                    (
                        SELECT max(
                            (regexp_match(
                                reference_no,
                                '^APP-' || to_char(current_date, 'YYYY') || '-([0-9]{6})$'
                            ))[1]::bigint
                        )
                        FROM registration_applications
                    ),
                    1
                ),
                EXISTS(
                    SELECT 1 FROM registration_applications
                     WHERE reference_no ~ (
                        '^APP-' || to_char(current_date, 'YYYY') || '-[0-9]{6}$'
                     )
                )
            )
            """
        )
    )
    application = (
        await conn.execute(
            text(
                """
                INSERT INTO registration_applications
                    (reference_no, applicant_person_id, applicant_subject, district_id, created_by_subject,
                     applicant_name, contact_email, contact_phone, property_description, approximate_location,
                     proposed_land_use, proposed_tenure_type, acquisition_basis)
                VALUES ('APP-2026-990001', CAST(:person AS uuid), 'seed:citizen-m4', CAST(:district AS uuid),
                        'seed:synthetic', 'Synthetic Citizen Applicant', 'citizen@example.invalid',
                        '+232 77 000 001', 'Synthetic M4 draft; not a parcel.',
                        'Synthetic Western Area Urban location.', 'RESIDENTIAL', 'UNDETERMINED',
                        'Synthetic prototype claim. LEGAL VALIDATION REQUIRED.')
                RETURNING id
                """
            ),
            {"person": str(person), "district": str(district)},
        )
    ).scalar_one()
    await conn.execute(
        text(
            """
            INSERT INTO application_events (application_id, event_type, actor_subject)
            VALUES (CAST(:app AS uuid), 'DRAFT_CREATED', 'seed:synthetic')
            """
        ),
        {"app": str(application)},
    )
    counts["applications"] = counts.get("applications", 0) + 1


# ---------------------------------------------------------------------------
# PR1-M6 officer review cases
# ---------------------------------------------------------------------------
SEED_OFFICER = "seed:synthetic-officer"
SEED_CITIZEN_M6 = "seed:citizen-m6"
#: PR2-M3: the seeded QA reviewer, never the seeded assigned surveyor (SoD-2).
SEED_QA_SURVEYOR = "seed:synthetic-qa-surveyor"
M6_ORIGIN = (-13.1700, 8.4500)
M6_SPACING = 0.001

#: (reference, label, slot). Slot n places the survey boundary at origin + n * spacing;
#: case F deliberately reuses case E's slot shifted by half a cell, so its accepted
#: boundary overlaps E's registered parcel and approval must fail the final check.
M6_CASES: tuple[tuple[str, str, float], ...] = (
    ("APP-2026-996001", "A: under review, survey awaiting decision", 0),
    ("APP-2026-996002", "B: survey accepted, awaiting registration decision", 1),
    ("APP-2026-996003", "C: survey rejected, case back under review", 2),
    ("APP-2026-996004", "D: survey correction requested, revision 2 assigned", 3),
    ("APP-2026-996005", "E: registered (prototype record)", 4),
    ("APP-2026-996006", "F: survey accepted, boundary overlaps E's registered parcel", 4.5),
)


async def _seed_pr2_m1_organizations_if_available(
    conn: AsyncConnection, counts: dict[str, int]
) -> None:
    """PR2-M1 synthetic organizations: the national registry and one district land office
    per seed district. Accounts, memberships, scopes and grants need Keycloak subjects, so
    they are created by `app.ops.identity_seed` after the provisioner has run."""
    present = (
        await conn.execute(text("SELECT to_regclass('public.organizations')"))
    ).scalar_one_or_none()
    if present is None:
        return
    from app.db.identity_fixtures import ORGANIZATIONS

    for spec in ORGANIZATIONS:
        result = await conn.execute(
            text(
                """
                INSERT INTO organizations (code, name, organization_type, district_id, parent_id)
                VALUES (:code, :name, :type,
                        (SELECT id FROM districts WHERE code = CAST(:district AS text)),
                        (SELECT id FROM organizations WHERE code = CAST(:parent AS text)))
                ON CONFLICT (code) DO NOTHING
                """
            ),
            {
                "code": spec.code,
                "name": spec.name,
                "type": spec.organization_type,
                "district": spec.district_code,
                "parent": spec.parent_code,
            },
        )
        counts["organizations"] = counts.get("organizations", 0) + (result.rowcount or 0)


async def _scalar(
    conn: AsyncConnection, sql: str, params: dict[str, object] | None = None
) -> object:
    """Execute; return the first column of the single row, or None for row-less statements."""
    result = await conn.execute(text(sql), params or {})
    return result.scalar_one_or_none() if result.returns_rows else None


def _m6_ring(slot: float) -> list[list[float]]:
    lon, lat = M6_ORIGIN
    if slot == int(slot):
        return square(lon + slot * M6_SPACING, lat)
    # Half-cell offset from the integer slot below it.
    return square(lon + int(slot) * M6_SPACING + CELL / 2, lat)


async def _seed_m6_cases_if_available(
    conn: AsyncConnection, crs: MeasurementCrs, counts: dict[str, int]
) -> None:
    """Six synthetic applications covering every officer review state (M6 spec §39).

    Every state is reached through the same guarded transitions the API uses:
    each status change carries its `application_events` transition row in the
    same transaction (the 0009 deferred trigger refuses it otherwise), surveys
    reach decisions only through a matching `survey_reviews` row, and the
    registered parcel is copied in SQL from the accepted review geometry.

    Limits, stated plainly:
    - Seeded documents are metadata only. No object exists in storage, so an
      officer download of a seeded document returns 503 `evidence_unavailable`.
    - Seeded validation reports say `spatialStatus: NOT_EVALUATED`. The seed does
      not run the validation pipeline and does not pretend that it did.
    - Seeded decisions are not API actions, so they have no `audit_events` rows.
    - The registered parcel is a PROTOTYPE record with ledger_status NOT_ANCHORED.
      No blockchain transaction exists for it. Not a legally binding land title.
    """
    present = (
        await conn.execute(text("SELECT to_regclass('public.survey_reviews')"))
    ).scalar_one_or_none()
    if present is None:
        return
    exists = (
        await conn.execute(
            text(
                "SELECT EXISTS (SELECT 1 FROM registration_applications "
                "WHERE reference_no = 'APP-2026-996001')"
            )
        )
    ).scalar_one()
    if exists:
        return

    # Imported here so an M3-only seed run does not depend on the M6 modules.
    from app.services.authorization import Capability

    # PR2-M3: on a schema with the survey QA gate, seeded acceptances go through QA.
    qa_gate = (
        await conn.execute(text("SELECT to_regclass('public.survey_qa_reviews')"))
    ).scalar_one_or_none() is not None

    async def run(sql: str, params: dict[str, object] | None = None) -> object:
        return await _scalar(conn, sql, params)

    async def transition(
        app: str,
        from_status: str,
        to_status: str,
        action: str,
        actor: str,
        capability: Capability,
        *,
        reason: str | None = None,
        survey: str | None = None,
        parcel: str | None = None,
    ) -> None:
        await run(
            """
            INSERT INTO application_events
                (application_id, event_type, actor_subject, event_data, from_status, to_status,
                 actor_capability, reason, survey_id, parcel_id)
            VALUES (CAST(:app AS uuid), :action, :actor, CAST(:data AS jsonb), :f, :t, :cap,
                    :reason, CAST(:survey AS uuid), CAST(:parcel AS uuid))
            """,
            {
                "app": app,
                "action": action,
                "actor": actor,
                "data": json.dumps({"surveyId": survey, "parcelId": parcel, "seed": True}),
                "f": from_status,
                "t": to_status,
                "cap": capability.value,
                "reason": reason,
                "survey": survey,
                "parcel": parcel,
            },
        )

    async def set_status(app: str, status: str, parcel: str | None = None) -> None:
        await run(
            """
            UPDATE registration_applications
               SET status = :s,
                   registered_parcel_id = COALESCE(CAST(:parcel AS uuid), registered_parcel_id)
             WHERE id = CAST(:app AS uuid)
            """,
            {"app": app, "s": status, "parcel": parcel},
        )

    async def assign_survey(
        app: str, *, version: int = 1, supersedes: str | None = None, note: str | None = None
    ) -> str:
        return str(
            await run(
                """
                INSERT INTO surveys
                    (registration_application_id, survey_purpose, assigned_surveyor_subject,
                     assigned_by_subject, capture_method, version, supersedes_survey_id,
                     assignment_instructions, notes)
                VALUES (CAST(:app AS uuid), 'NEW_REGISTRATION', :surveyor, :officer,
                        'GNSS_HANDHELD', :version, CAST(:supersedes AS uuid), :note,
                        'Synthetic M6 seed survey')
                RETURNING id
                """,
                {
                    "app": app,
                    "surveyor": SEED_SURVEYOR,
                    "officer": SEED_OFFICER,
                    "version": version,
                    "supersedes": supersedes,
                    "note": note,
                },
            )
        )

    async def capture_and_submit(survey: str, ring: list[list[float]]) -> None:
        captured_at = datetime(2026, 10, 20, 9, 0, tzinfo=UTC)
        for sequence, (lon, lat) in enumerate(ring[:-1], start=1):
            await run(
                """
                INSERT INTO survey_points
                    (survey_id, sequence, latitude, longitude, horizontal_accuracy_m,
                     captured_at, source)
                VALUES (CAST(:s AS uuid), :seq, :lat, :lon, 3.0, :at, 'synthetic-seed')
                """,
                {"s": survey, "seq": sequence, "lat": lat, "lon": lon, "at": captured_at},
            )
        await run(
            """
            UPDATE surveys SET status = 'IN_PROGRESS', started_at = :at,
                   draft_geometry = sl_survey_draft_polygon(id),
                   capture_version = capture_version + 1
             WHERE id = CAST(:s AS uuid)
            """,
            {"s": survey, "at": captured_at},
        )
        await run(
            """
            UPDATE surveys SET status = 'SUBMITTED_FOR_REVIEW', completed_at = :at,
                   submitted_at = :at, capture_version = capture_version + 1
             WHERE id = CAST(:s AS uuid)
            """,
            {"s": survey, "at": captured_at},
        )

    async def review(
        survey: str,
        app: str,
        decision: str,
        *,
        reason: str | None = None,
        successor: str | None = None,
    ) -> str:
        """Record a survey decision exactly as the API stores it (geometry copied in SQL)."""
        if decision == "ACCEPTED" and qa_gate:
            # PR2-M3 (ADR-0022 C-4): acceptance needs an approved QA review by someone
            # other than the assigned surveyor. Same rule as the API, in SQL.
            await run(
                "UPDATE surveys SET status = 'QA_IN_REVIEW' WHERE id = CAST(:s AS uuid)",
                {"s": survey},
            )
            await run(
                """
                INSERT INTO survey_qa_reviews
                    (survey_id, survey_capture_version, survey_revision, decision, checks,
                     reviewed_geometry_sha256, reviewed_by_subject, idempotency_key,
                     request_sha256)
                SELECT s.id, s.capture_version, s.version, 'APPROVED', CAST(:checks AS jsonb),
                       repeat('0', 64), :qa, :key, encode(sha256(convert_to(:key, 'UTF8')), 'hex')
                  FROM surveys s WHERE s.id = CAST(:s AS uuid)
                RETURNING id
                """,
                {
                    "s": survey,
                    "qa": SEED_QA_SURVEYOR,
                    "key": f"seed-m6-qa-{survey}",
                    "checks": json.dumps(
                        {"source": "SYNTHETIC_SEED", "note": "Seeded QA fixture; not evaluated."}
                    ),
                },
            )
            await run(
                "UPDATE surveys SET status = 'QA_APPROVED' WHERE id = CAST(:s AS uuid)",
                {"s": survey},
            )
        review_id = str(
            await run(
                """
                INSERT INTO survey_reviews
                    (survey_id, application_id, decision, survey_capture_version,
                     survey_revision, accepted_geometry, area_sqm, perimeter_m,
                     measurement_srid, validation_report, reason, successor_survey_id,
                     decided_by_subject, idempotency_key, request_sha256)
                SELECT s.id, CAST(:app AS uuid), :d, s.capture_version, s.version,
                       CASE WHEN :d = 'ACCEPTED' THEN s.draft_geometry END,
                       CASE WHEN :d = 'ACCEPTED' THEN round(CAST(ST_Area(ST_Transform(
                           s.draft_geometry, CAST(:msrid AS integer))) AS numeric), 2) END,
                       CASE WHEN :d = 'ACCEPTED' THEN round(CAST(ST_Perimeter(ST_Transform(
                           s.draft_geometry, CAST(:msrid AS integer))) AS numeric), 2) END,
                       CASE WHEN :d = 'ACCEPTED' THEN CAST(:msrid AS integer) END,
                       CAST(:report AS jsonb), :reason, CAST(:successor AS uuid),
                       :officer, :key, encode(sha256(convert_to(:key, 'UTF8')), 'hex')
                  FROM surveys s WHERE s.id = CAST(:s AS uuid)
                RETURNING id
                """,
                {
                    "s": survey,
                    "app": app,
                    "d": decision,
                    "msrid": crs.measurement_srid,
                    "report": json.dumps(_seed_report(crs.measurement_srid)),
                    "reason": reason,
                    "successor": successor,
                    "officer": SEED_OFFICER,
                    "key": f"seed-m6-review-{survey}",
                },
            )
        )
        await run(
            "UPDATE surveys SET status = :d WHERE id = CAST(:s AS uuid)",
            {"s": survey, "d": decision},
        )
        return review_id

    person = str(
        await run(
            "INSERT INTO persons (display_name) VALUES ('Synthetic M6 Applicant') RETURNING id"
        )
    )
    await run(
        """
        INSERT INTO citizen_profiles (keycloak_subject, person_id)
        VALUES (:subject, CAST(:person AS uuid))
        ON CONFLICT (keycloak_subject) DO NOTHING
        """,
        {"subject": SEED_CITIZEN_M6, "person": person},
    )
    district, community = (
        await conn.execute(
            text(
                """
                SELECT d.id, c.id FROM districts d
                  JOIN communities c ON c.district_id = d.id AND c.code = 'SYN-WAU-03'
                 WHERE d.code = 'WAU'
                """
            )
        )
    ).one()

    registered_e: str | None = None
    for reference, label, slot in M6_CASES:
        case = reference[-1]
        app = str(
            await run(
                """
                INSERT INTO registration_applications
                    (reference_no, applicant_person_id, applicant_subject, district_id,
                     community_id, created_by_subject, applicant_name, contact_email,
                     contact_phone, property_description, approximate_location,
                     proposed_land_use, proposed_tenure_type, acquisition_basis)
                VALUES (:ref, CAST(:person AS uuid), :citizen, CAST(:district AS uuid),
                        CAST(:community AS uuid), :citizen, 'Synthetic M6 Applicant',
                        'm6-applicant@example.invalid', '+232 77 000 006', :description,
                        'Synthetic Western Area Urban location (M6 seed).', 'RESIDENTIAL',
                        'FREEHOLD', 'Synthetic prototype claim. LEGAL VALIDATION REQUIRED.')
                RETURNING id
                """,
                {
                    "ref": reference,
                    "person": person,
                    "citizen": SEED_CITIZEN_M6,
                    "district": str(district),
                    "community": str(community),
                    "description": f"Synthetic M6 review case {label}. Not a real parcel.",
                },
            )
        )
        await run(
            """
            INSERT INTO application_events (application_id, event_type, actor_subject)
            VALUES (CAST(:app AS uuid), 'DRAFT_CREATED', :citizen)
            """,
            {"app": app, "citizen": SEED_CITIZEN_M6},
        )
        # Metadata only: no object is written to storage (see the docstring).
        await run(
            """
            INSERT INTO application_documents
                (application_id, document_type, version_no, original_filename, object_key,
                 content_type, size_bytes, sha256, storage_etag, uploaded_by_subject)
            VALUES (CAST(:app AS uuid), 'PROOF_OF_CLAIM', 1, 'synthetic-proof-of-claim.pdf',
                    :key, 'application/pdf', 1024,
                    encode(sha256(convert_to(:key, 'UTF8')), 'hex'), 'seed-metadata-only',
                    :citizen)
            """,
            {
                "app": app,
                "key": f"seed/m6/{reference}/proof-of-claim.pdf",
                "citizen": SEED_CITIZEN_M6,
            },
        )
        await set_status(app, "READY_FOR_SUBMISSION")
        await run(
            """
            UPDATE registration_applications
               SET status = 'SUBMITTED', submission_idempotency_key = :key,
                   submitted_applicant_name = applicant_name,
                   submitted_contact_email = contact_email,
                   submitted_contact_phone = contact_phone, submitted_at = now()
             WHERE id = CAST(:app AS uuid)
            """,
            {"app": app, "key": f"seed-m6-submit-{reference}"},
        )
        await transition(
            app,
            "READY_FOR_SUBMISSION",
            "SUBMITTED",
            "APPLICATION_SUBMITTED",
            SEED_CITIZEN_M6,
            Capability.APPLICATION_SUBMIT,
        )
        await set_status(app, "UNDER_REVIEW")
        await transition(
            app,
            "SUBMITTED",
            "UNDER_REVIEW",
            "REVIEW_STARTED",
            SEED_OFFICER,
            Capability.APPLICATION_REVIEW,
        )

        survey = await assign_survey(app)
        await capture_and_submit(survey, _m6_ring(slot))
        counts["m6_surveys"] = counts.get("m6_surveys", 0) + 1

        if case in ("2", "5", "6"):
            await review(survey, app, "ACCEPTED")
            await set_status(app, "SURVEY_ACCEPTED")
            await transition(
                app,
                "UNDER_REVIEW",
                "SURVEY_ACCEPTED",
                "SURVEY_ACCEPTED",
                SEED_OFFICER,
                Capability.SURVEY_REVIEW,
                survey=survey,
            )
        elif case == "3":
            reason = "Synthetic seed: boundary evidence rejected for the M6 demo."
            await review(survey, app, "REJECTED", reason=reason)
            await set_status(app, "UNDER_REVIEW")
            await transition(
                app,
                "UNDER_REVIEW",
                "UNDER_REVIEW",
                "SURVEY_REJECTED",
                SEED_OFFICER,
                Capability.SURVEY_REVIEW,
                reason=reason,
                survey=survey,
            )
        elif case == "4":
            reason = "Synthetic seed: re-capture the north-east corner."
            successor = await assign_survey(
                app,
                version=2,
                supersedes=survey,
                note=f"CORRECTION REQUESTED (revision 1): {reason}",
            )
            await review(survey, app, "CORRECTION_REQUESTED", reason=reason, successor=successor)
            await set_status(app, "SURVEY_CORRECTION_REQUESTED")
            await transition(
                app,
                "UNDER_REVIEW",
                "SURVEY_CORRECTION_REQUESTED",
                "SURVEY_CORRECTION_REQUESTED",
                SEED_OFFICER,
                Capability.SURVEY_REVIEW,
                reason=reason,
                survey=survey,
            )
            await run(
                """
                INSERT INTO application_notifications
                    (application_id, recipient_subject, notification_type)
                VALUES (CAST(:app AS uuid), :citizen, 'SURVEY_CORRECTION_REQUESTED')
                ON CONFLICT (application_id, recipient_subject, notification_type) DO NOTHING
                """,
                {"app": app, "citizen": SEED_CITIZEN_M6},
            )
            counts["m6_surveys"] += 1

        if case == "5":
            registered_e = await _seed_m6_register(
                conn, crs, app, survey, reference, transition, set_status
            )
        counts["m6_applications"] = counts.get("m6_applications", 0) + 1

    if registered_e is not None:
        counts["m6_registered_parcels"] = 1


def _seed_report(measurement_srid: int) -> dict[str, object]:
    """An honest placeholder: the seed never ran the validation pipeline."""
    return {
        "source": "SYNTHETIC_SEED",
        "geometryValid": None,
        "storageSrid": 4326,
        "measurementSrid": measurement_srid,
        "spatialStatus": "NOT_EVALUATED",
        "hasConflicts": None,
        "failure": None,
        "measurement": None,
        "relationships": [],
        "steps": [],
        "note": "Seeded fixture. The validation pipeline was not run for this record.",
    }


async def _seed_m6_register(
    conn: AsyncConnection,
    crs: MeasurementCrs,
    app: str,
    survey: str,
    reference: str,
    transition: Callable[..., Awaitable[None]],
    set_status: Callable[..., Awaitable[None]],
) -> str:
    """Case E: the same atomic registration the API performs, inside the seed transaction."""
    from app.services.authorization import Capability

    async def run(sql: str, params: dict[str, object]) -> object:
        return await _scalar(conn, sql, params)

    review_id = str(
        await run(
            "SELECT id FROM survey_reviews WHERE survey_id = CAST(:s AS uuid) "
            "AND decision = 'ACCEPTED'",
            {"s": survey},
        )
    )
    parcel = str(
        await run(
            """
            INSERT INTO parcels
                (parcel_ref, district_id, community_id, geometry, measurement_srid, status,
                 land_use, tenure_type, source_survey_id, registration_application_id,
                 data_origin, created_by_subject, registered_at, registered_by_subject)
            SELECT 'SL-WAU-996005', a.district_id, a.community_id, ST_Multi(r.accepted_geometry),
                   CAST(:msrid AS integer), 'REGISTERED', a.proposed_land_use,
                   a.proposed_tenure_type,
                   r.survey_id, a.id, 'SYNTHETIC_SEED', :officer, now(), :officer
              FROM survey_reviews r
              JOIN registration_applications a ON a.id = r.application_id
             WHERE r.id = CAST(:review AS uuid)
            RETURNING id
            """,
            {"msrid": crs.measurement_srid, "officer": SEED_OFFICER, "review": review_id},
        )
    )
    key = f"seed-m6-register-{reference}"
    decision = str(
        await run(
            """
            INSERT INTO registration_decisions
                (application_id, decision, application_version, survey_review_id, survey_id,
                 parcel_id, interest_type, final_validation_report, reason,
                 decided_by_subject, idempotency_key, request_sha256)
            SELECT a.id, 'APPROVED', a.version, CAST(:review AS uuid), CAST(:survey AS uuid),
                   CAST(:parcel AS uuid), 'FREEHOLD_SOLE', CAST(:report AS jsonb),
                   'Synthetic seed approval (prototype record only).', :officer, :key,
                   encode(sha256(convert_to(:key, 'UTF8')), 'hex')
              FROM registration_applications a WHERE a.id = CAST(:app AS uuid)
            RETURNING id
            """,
            {
                "app": app,
                "review": review_id,
                "survey": survey,
                "parcel": parcel,
                "report": json.dumps(_seed_report(crs.measurement_srid)),
                "officer": SEED_OFFICER,
                "key": key,
            },
        )
    )
    await run(
        """
        INSERT INTO ownership_interests
            (parcel_id, person_id, interest_type, share_numerator, share_denominator,
             start_date, source_event, created_by_subject, registration_decision_id)
        SELECT CAST(:parcel AS uuid), a.applicant_person_id, 'FREEHOLD_SOLE', 1, 1,
               current_date, 'INITIAL_REGISTRATION', :officer, CAST(:decision AS uuid)
          FROM registration_applications a WHERE a.id = CAST(:app AS uuid)
        RETURNING id
        """,
        {"app": app, "parcel": parcel, "officer": SEED_OFFICER, "decision": decision},
    )
    await set_status(app, "REGISTERED", parcel)
    await transition(
        app,
        "SURVEY_ACCEPTED",
        "REGISTERED",
        "REGISTRATION_APPROVED",
        SEED_OFFICER,
        Capability.APPLICATION_APPROVE,
        survey=survey,
        parcel=parcel,
    )
    facts = json.dumps({"parcelId": parcel, "surveyId": survey, "seed": True})
    for event in ("PARCEL_REGISTERED", "OWNERSHIP_REGISTERED"):
        await run(
            """
            INSERT INTO application_events (application_id, event_type, actor_subject, event_data)
            VALUES (CAST(:app AS uuid), :event, :officer, CAST(:facts AS jsonb))
            RETURNING id
            """,
            {"app": app, "event": event, "officer": SEED_OFFICER, "facts": facts},
        )
    await run(
        """
        INSERT INTO application_notifications (application_id, recipient_subject, notification_type)
        VALUES (CAST(:app AS uuid), :citizen, 'REGISTRATION_COMPLETED')
        ON CONFLICT (application_id, recipient_subject, notification_type) DO NOTHING
        RETURNING id
        """,
        {"app": app, "citizen": SEED_CITIZEN_M6},
    )
    return parcel


async def main() -> int:
    settings = get_settings()
    if not settings.is_prototype:
        print("Refusing to seed: the API is not configured in prototype mode.", file=sys.stderr)
        return 2
    crs = resolve_measurement_crs(settings)
    url = os.environ.get("ALEMBIC_DATABASE_URL") or settings.database_url
    engine = create_async_engine(url, poolclass=NullPool)
    try:
        async with engine.begin() as conn:
            await assert_prototype_database(conn)
            counts = await seed(conn, crs)
    finally:
        await engine.dispose()
    print("seed: synthetic M3 fixtures " + ", ".join(f"{k}+{v}" for k, v in counts.items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
