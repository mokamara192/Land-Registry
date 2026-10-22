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
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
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
