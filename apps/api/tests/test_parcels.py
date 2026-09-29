import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from uuid import uuid4

import psycopg
import pytest
from conftest import insert
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from test_identity_changes import caller, execute, identity_data

from app.infrastructure.database import Database
from app.main import create_app
from app.modules.parcels.models import Geometry


def polygon(x=-13.0, y=8.0, size=0.001):
    return dict(
        type="Polygon",
        coordinates=[[[x, y], [x + size, y], [x + size, y + size], [x, y + size], [x, y]]],
    )


@pytest.fixture
def parcel_data(admin, seeded):
    data = identity_data.__wrapped__(admin, seeded)
    for actor in data["actors"][:2]:
        for code in ("parcel.read", "parcel.draft.manage", "parcel.spatial.check"):
            permission = admin.execute(
                "SELECT id FROM iam.permissions WHERE code=%s", (code,)
            ).fetchone()[0]
            grant, version = uuid4(), uuid4()
            insert(admin, "iam.grants", id=grant, user_id=actor, lock_version=1)
            admin.execute(
                "INSERT INTO iam.grant_versions(id,grant_id,revision,permission_id,"
                "scope_kind,jurisdiction_id,state,valid_from,valid_until,approved_by,"
                "policy_version_id) "
                "VALUES(%s,%s,1,%s,'JURISDICTION',%s,'ACTIVE',"
                "clock_timestamp()-interval '1 hour',clock_timestamp()+interval '1 hour',%s,%s)",
                (version, grant, permission, data["jurisdiction"], actor, data["policy"]),
            )
            admin.execute(
                "UPDATE iam.grants SET current_version_id=%s WHERE id=%s", (version, grant)
            )
    admin.commit()
    return data


@pytest.fixture
def database(runtime_settings):
    db = Database(runtime_settings)
    yield db
    db.close()


def command(db, data, action="CREATE", target=None, payload=None, operation=None, actor=None):
    target = target or uuid4()
    payload = (
        payload
        if payload is not None
        else dict(
            expectedVersion="0",
            jurisdictionId=str(data["jurisdiction"]),
            landUseTypeId=None,
            geometry=polygon(),
        )
    )
    operation = operation or uuid4()
    result = execute(
        db,
        actor or caller(data["actors"][0]),
        "SELECT gis.parcel_mutate(:operation,:action,:target,CAST(:p AS jsonb),"
        ":policy,:manifest,:correlation)",
        dict(
            operation=operation,
            action=action,
            target=target,
            p=json.dumps(payload),
            policy=data["policy"],
            manifest=data["manifest"],
            correlation=uuid4(),
        ),
    )
    return target, operation, payload, result


def analyze(db, data, shape, other=None):
    return execute(
        db,
        caller(data["actors"][0]),
        "SELECT gis.parcel_analyze(:jurisdiction,CAST(:g AS jsonb),CAST(:other AS jsonb))",
        dict(
            jurisdiction=data["jurisdiction"],
            g=json.dumps(shape),
            other=json.dumps(other) if other else None,
        ),
    )


@pytest.mark.database
def test_create_update_retire_history_audit_and_replay(database, parcel_data, admin):
    data = parcel_data
    target, operation, payload, first = command(database, data)
    assert first["recordState"] == "PROVISIONAL" and first["version"] == "1"
    assert first["boundaryVersionId"] is None and first["officialNumber"] is None
    assert 12000 < float(first["indicativeAreaM2"]) < 12500
    assert command(database, data, target=target, operation=operation, payload=payload)[3] == first
    updated = command(
        database,
        data,
        "UPDATE",
        target,
        payload | {"expectedVersion": "1", "geometry": polygon(size=0.002)},
    )[3]
    assert updated["version"] == "2"
    retired = command(database, data, "RETIRE", target, {"expectedVersion": "2"})[3]
    assert retired["recordState"] == "RETIRED" and retired["version"] == "3"
    history = execute(
        database, caller(data["actors"][0]), "SELECT gis.parcel_history(:id,0,10)", dict(id=target)
    )
    assert [v["action"] for v in history["items"]] == ["CREATE", "UPDATE", "RETIRE"]
    original = execute(
        database, caller(data["actors"][0]), "SELECT gis.parcel_get(:id,1)", dict(id=target)
    )
    assert original["geometry"] == polygon()
    assert (
        admin.execute(
            "SELECT count(*) FROM ops.domain_events WHERE aggregate_id=%s", (target,)
        ).fetchone()[0]
        == 3
    )
    assert (
        admin.execute(
            "SELECT count(*) FROM ops.audit_entries WHERE resource_id=%s "
            "AND stream_ref='parcel.draft'",
            (target,),
        ).fetchone()[0]
        == 3
    )
    with pytest.raises(psycopg.errors.CheckViolation):
        admin.execute("DELETE FROM gis.parcel_draft_versions WHERE parcel_id=%s", (target,))
    admin.rollback()
    with pytest.raises(DBAPIError):
        command(database, data, "UPDATE", target, payload | {"expectedVersion": "3"})


@pytest.mark.database
@pytest.mark.parametrize(
    "relation,shape",
    [
        ("EQUAL", polygon()),
        ("WITHIN_EXISTING", polygon(-12.9998, 8.0002, 0.0002)),
        ("CONTAINS_EXISTING", polygon(-13.0005, 7.9995, 0.002)),
        ("TOUCHES", polygon(-12.999, 8, 0.001)),
        ("AREA_INTERSECTION", polygon(-12.9995, 8, 0.001)),
        ("DISJOINT", polygon(-12.99, 8, 0.001)),
    ],
)
def test_exact_preview_relations(database, parcel_data, relation, shape):
    result = analyze(database, parcel_data, shape, polygon())
    assert result["comparison"]["relation"] == relation
    assert result["authoritative"] is False and result["reservesLand"] is False
    if relation in {"TOUCHES", "DISJOINT"}:
        assert float(result["comparison"]["indicativeIntersectionM2"]) == 0


@pytest.mark.database
def test_holes_multipart_and_invalid_topology(database, parcel_data):
    outer = polygon(size=0.003)
    hole = polygon(-12.999, 8.001, 0.001)
    with_hole = dict(type="Polygon", coordinates=outer["coordinates"] + hole["coordinates"])
    assert analyze(database, parcel_data, with_hole)["valid"] is True
    multi = dict(
        type="MultiPolygon", coordinates=[polygon()["coordinates"], polygon(-12.99)["coordinates"]]
    )
    assert analyze(database, parcel_data, multi)["valid"] is True
    bow = dict(
        type="Polygon",
        coordinates=[[[-13, 8], [-12.999, 8.001], [-12.999, 8], [-13, 8.001], [-13, 8]]],
    )
    assert analyze(database, parcel_data, bow)["valid"] is False
    with pytest.raises(DBAPIError):
        command(
            database,
            parcel_data,
            payload=dict(
                expectedVersion="0", jurisdictionId=str(parcel_data["jurisdiction"]), geometry=bow
            ),
        )


@pytest.mark.parametrize(
    "shape",
    [
        dict(type="Point", coordinates=[-13, 8]),
        dict(type="Polygon", coordinates=[[[-13, 8], [-12, 8], [-12, 9], [-13, 9]]]),
        dict(type="Polygon", coordinates=[[[-13, 8, 1], [-12, 8, 1], [-12, 9, 1], [-13, 8, 1]]]),
        polygon(300),
        polygon(size=2),
        polygon() | {"crs": {"name": "EPSG:32628"}},
        dict(type="Polygon", coordinates=[[[True, 8], [-12, 8], [-12, 9], [True, 8]]]),
    ],
)
def test_geojson_structure_rejects_unsafe_input(shape):
    with pytest.raises(ValueError):
        Geometry.model_validate(shape)


@pytest.mark.database
def test_replay_change_stale_version_and_concurrent_edit(database, parcel_data):
    data = parcel_data
    target, operation, payload, _ = command(database, data)
    with pytest.raises(DBAPIError):
        command(
            database,
            data,
            target=target,
            operation=operation,
            payload=payload | {"geometry": polygon(size=0.002)},
        )

    def edit(size):
        try:
            return command(
                database,
                data,
                "UPDATE",
                target,
                payload | {"expectedVersion": "1", "geometry": polygon(size=size)},
            )[3]["version"]
        except DBAPIError as error:
            return error.orig.sqlstate

    with ThreadPoolExecutor(max_workers=2) as executor:
        assert sorted(executor.map(edit, [0.002, 0.003])) == ["2", "40001"]


@pytest.mark.database
def test_current_scope_and_fresh_mfa(database, parcel_data, admin):
    data = parcel_data
    with pytest.raises(DBAPIError):
        command(database, data, actor=caller(data["actors"][0], methods=()))
    target, operation, payload, _ = command(database, data)
    with pytest.raises(DBAPIError):
        execute(
            database, caller(data["actors"][2]), "SELECT gis.parcel_get(:id,NULL)", dict(id=target)
        )
    admin.execute(
        "UPDATE iam.grants SET current_version_id=NULL WHERE user_id=%s", (data["actors"][0],)
    )
    admin.commit()
    with pytest.raises(DBAPIError):
        command(database, data, target=target, operation=operation, payload=payload)


@pytest.mark.database
def test_linked_or_accepted_parcel_cannot_be_retired(database, parcel_data, admin):
    data = parcel_data
    target, _, _, _ = command(database, data)
    insert(
        admin,
        "registry.land_rights",
        id=uuid4(),
        parcel_id=target,
        right_kind="OWNERSHIP",
        lock_version=1,
    )
    admin.commit()
    with pytest.raises(DBAPIError):
        command(database, data, "RETIRE", target, {"expectedVersion": "1"})
    assert (
        admin.execute(
            "SELECT record_state FROM registry.parcels WHERE id=%s", (target,)
        ).fetchone()[0]
        == "PROVISIONAL"
    )


@pytest.mark.database
@pytest.mark.parametrize(
    "shape",
    [
        polygon(300),
        polygon(size=2),
        polygon() | {"crs": {"name": "EPSG:32628"}},
        dict(type="Polygon", coordinates=[[[True, 8], [-12, 8], [-12, 9], [True, 8]]]),
    ],
)
def test_database_revalidates_geometry_without_http(database, parcel_data, shape):
    with pytest.raises(DBAPIError) as rejected:
        analyze(database, parcel_data, shape)
    assert rejected.value.orig.sqlstate == "22023"


def seed_draft_grid(admin, data, count, clustered=False, complex_shape=False):
    """Administrator-only synthetic geometry fixture; never an application seed/acceptance path."""
    geometry = (
        "public.ST_Buffer(public.ST_SetSRID(public.ST_Point(-11,9),4326),0.001,124)"
        if complex_shape
        else "public.ST_MakeEnvelope(-11+(n%%40)*step,9+(n/40)*step,"
        "-10.999+(n%%40)*step,9.001+(n/40)*step,4326)"
    )
    admin.execute(
        "WITH roots AS (INSERT INTO registry.parcels(id,jurisdiction_id,record_state,"
        "lock_version,current_draft_id) SELECT id,%s,'PROVISIONAL',1,id FROM "
        "(SELECT gen_random_uuid() id FROM generate_series(1,%s)) a RETURNING id),"
        "shapes AS (SELECT id,row_number() OVER ()::int n,%s::float8 step FROM roots) "
        "INSERT INTO gis.parcel_draft_versions(id,parcel_id,revision,action,jurisdiction_id,"
        "geom,indicative_area_m2,indicative_perimeter_m,actor_id,policy_version_id,manifest_id,"
        "correlation_id) SELECT id,id,1,'CREATE',%s,g,public.ST_Area(g::public.geography),"
        "public.ST_Perimeter(g::public.geography),%s,%s,%s,gen_random_uuid() "
        "FROM (SELECT id," + geometry + " g FROM shapes) generated",
        (
            data["jurisdiction"],
            count,
            0.000001 if clustered else 0.01,
            data["jurisdiction"],
            data["actors"][0],
            data["policy"],
            data["manifest"],
        ),
    )
    admin.commit()


@pytest.mark.database
def test_preview_and_map_budgets_are_explicit(database, parcel_data, admin):
    data = parcel_data
    seed_draft_grid(admin, data, 11, complex_shape=True)
    query = "SELECT gis.parcel_map(:j,-11.1,8.9,-10.9,9.1,:cursor,50)"
    first = execute(
        database, caller(data["actors"][0]), query, dict(j=data["jurisdiction"], cursor=None)
    )
    assert len(first["features"]) == 10 and first["hasMore"] and first["nextCursor"]
    second = execute(
        database,
        caller(data["actors"][0]),
        query,
        dict(j=data["jurisdiction"], cursor=first["nextCursor"]),
    )
    assert len(second["features"]) == 1 and not second["hasMore"]
    seed_draft_grid(admin, data, 210, clustered=True)
    preview = analyze(database, data, polygon(-11, 9, 0.003))
    assert not preview["previewComplete"] and preview["finalAcceptanceRequired"]
    assert len(preview["matches"]) == 200


@pytest.mark.database
def test_selective_spatial_query_uses_gist(database, parcel_data, admin):
    seed_draft_grid(admin, parcel_data, 1400)
    admin.execute("ANALYZE gis.parcel_draft_versions")
    plan = admin.execute(
        "EXPLAIN (ANALYZE,BUFFERS,FORMAT JSON) SELECT id FROM gis.parcel_draft_versions "
        "WHERE geom OPERATOR(public.&&) public.ST_MakeEnvelope(-10.81,9.11,-10.808,9.112,4326)"
    ).fetchone()[0]
    assert "ix_parcel_draft_geom" in json.dumps(plan)
    assert plan[0]["Plan"]["Actual Rows"] >= 1


@pytest.mark.database
def test_accepted_record_reads_do_not_relabel_or_mutate_drafts(database, parcel_data, admin):
    # Structural fixture only: invented evidence must never authorize a real boundary.
    data = parcel_data
    target, _, _, _ = command(database, data)
    now = datetime.now(UTC)
    ids = {
        key: uuid4()
        for key in (
            "case",
            "decision",
            "device",
            "survey",
            "version",
            "signature",
            "transform",
            "boundary",
        )
    }
    insert(
        admin,
        "workflow.cases",
        id=ids["case"],
        kind="REGISTRATION",
        jurisdiction_id=data["jurisdiction"],
        policy_version_id=data["policy"],
        state_code="SYNTHETIC_FIXTURE",
        lock_version=1,
        prepared_by=data["actors"][0],
    )
    insert(
        admin,
        "workflow.decisions",
        id=ids["decision"],
        case_id=ids["case"],
        decision_kind="SYNTHETIC_FIXTURE",
        outcome="APPROVE",
        preparer_id=data["actors"][0],
        approver_id=data["actors"][1],
        policy_version_id=data["policy"],
        manifest_id=data["manifest"],
        authority_manifest_id=data["manifest"],
        assurance_observed_at=now,
        reason_document_version_id=data["version"],
    )
    insert(
        admin,
        "field.devices",
        id=ids["device"],
        user_id=data["actors"][0],
        public_key_evidence_id=data["version"],
        state="ACTIVE",
        key_version=1,
    )
    insert(
        admin,
        "evidence.signatures",
        id=ids["signature"],
        manifest_id=data["manifest"],
        signature_evidence_version_id=data["version"],
        key_ref="SYNTHETIC_FIXTURE",
        algorithm_code="SYNTHETIC_FIXTURE",
        input_sha256=b"x" * 32,
        policy_version_id=data["policy"],
        verified_at=now,
    )
    insert(
        admin,
        "field.surveys",
        id=ids["survey"],
        case_id=ids["case"],
        parcel_id=target,
        assigned_user_id=data["actors"][0],
        assignment_version=1,
        state="ACCEPTED",
    )
    insert(
        admin,
        "field.survey_versions",
        id=ids["version"],
        survey_id=ids["survey"],
        revision=1,
        device_id=ids["device"],
        surveyed_by=data["actors"][0],
        assignment_version=1,
        manifest_id=data["manifest"],
        signature_id=ids["signature"],
        capture_started_at=now,
        capture_ended_at=now,
    )
    admin.execute(
        "INSERT INTO gis.crs_definitions(srid,is_projected,linear_unit_code,"
        "authority_definition,control_manifest_id,policy_version_id) VALUES "
        "(4326,false,'degree','SYNTHETIC_FIXTURE',%s,%s) ON CONFLICT DO NOTHING",
        (data["manifest"], data["policy"]),
    )
    insert(
        admin,
        "gis.transformations",
        id=ids["transform"],
        source_srid=4326,
        target_srid=4326,
        operation_definition="SYNTHETIC_FIXTURE",
        proj_version="synthetic",
        postgis_version="synthetic",
        grid_manifest_id=data["manifest"],
        control_manifest_id=data["manifest"],
        policy_version_id=data["policy"],
    )
    admin.execute(
        "INSERT INTO gis.boundary_versions(id,parcel_id,revision,survey_version_id,srid,geom,"
        "search_geom,analysis_transformation_id,search_transformation_id,area_m2,perimeter_m,"
        "measurement_method,decision_id,manifest_id) "
        "SELECT %s,%s,1,%s,4326,g,g,%s,%s,1,1,'SYNTHETIC_FIXTURE',%s,%s "
        "FROM (SELECT public.ST_GeomFromGeoJSON(%s) g) shape",
        (
            ids["boundary"],
            target,
            ids["version"],
            ids["transform"],
            ids["transform"],
            ids["decision"],
            data["manifest"],
            json.dumps(polygon(size=0.002)),
        ),
    )
    admin.execute(
        "UPDATE registry.parcels SET current_boundary_id=%s,record_state='REGISTERED',"
        "official_number=%s,registered_decision_id=%s WHERE id=%s",
        (ids["boundary"], "SYNTHETIC-" + str(target), ids["decision"], target),
    )
    admin.commit()
    result = execute(
        database, caller(data["actors"][0]), "SELECT gis.parcel_get(:id,NULL)", dict(id=target)
    )
    assert result["geometryStatus"] == "ACCEPTED_RECORD" and result["geometryOmitted"]
    assert result["indicativeAreaM2"] is None and result["measurementMethod"] is None
    preview = analyze(database, data, polygon(size=0.002))
    match = next(m for m in preview["matches"] if m["parcelId"] == str(target))
    assert match["relation"] == "EQUAL" and match["geometryStatus"] == "ACCEPTED_RECORD"
    for action in ("UPDATE", "RETIRE"):
        with pytest.raises(DBAPIError):
            command(database, data, action, target, {"expectedVersion": "1"})
    original = execute(
        database, caller(data["actors"][0]), "SELECT gis.parcel_get(:id,1)", dict(id=target)
    )
    assert original["geometryStatus"] == "DRAFT" and original["geometry"] == polygon()


@pytest.mark.database
def test_restricted_intersection_is_opaque(database, parcel_data, admin):
    data = parcel_data
    target, _, _, _ = command(database, data)
    hidden = uuid4()
    insert(
        admin,
        "ref.administrative_units",
        id=hidden,
        kind="DISTRICT",
        code=str(hidden),
        name="Synthetic hidden",
        revision=1,
    )
    admin.execute("UPDATE registry.parcels SET jurisdiction_id=%s WHERE id=%s", (hidden, target))
    admin.commit()
    result = analyze(database, data, polygon())
    assert result["restrictedReviewRequired"] is True
    assert str(target) not in json.dumps(result) and str(hidden) not in json.dumps(result)


@pytest.mark.database
def test_map_search_pagination_and_no_direct_writes(database, parcel_data):
    data = parcel_data
    for i in range(3):
        command(
            database,
            data,
            payload=dict(
                expectedVersion="0",
                jurisdictionId=str(data["jurisdiction"]),
                geometry=polygon(-13 + i * 0.01),
            ),
        )
    first = execute(
        database,
        caller(data["actors"][0]),
        "SELECT gis.parcel_search(:j,NULL,NULL,NULL,2)",
        dict(j=data["jurisdiction"]),
    )
    assert first["hasMore"] and len(first["items"]) == 2
    last = execute(
        database,
        caller(data["actors"][0]),
        "SELECT gis.parcel_search(:j,NULL,NULL,:cursor,2)",
        dict(j=data["jurisdiction"], cursor=first["nextCursor"]),
    )
    assert len(last["items"]) == 1 and not last["hasMore"]
    features = execute(
        database,
        caller(data["actors"][0]),
        "SELECT gis.parcel_map(:j,-13.1,7.9,-12.8,8.2,NULL,2)",
        dict(j=data["jurisdiction"]),
    )
    assert features["type"] == "FeatureCollection" and features["hasMore"]
    assert all(f["properties"]["displayOnly"] for f in features["features"])
    with database.engine.begin() as connection, pytest.raises(DBAPIError):
        connection.execute(text("SET ROLE dlrbvp_gis"))
    with database.engine.begin() as connection, pytest.raises(DBAPIError):
        connection.execute(text("UPDATE registry.parcels SET record_state='RETIRED'"))
    with database.engine.begin() as connection, pytest.raises(DBAPIError):
        connection.execute(text("SELECT gis.parcel_require_unlinked(gen_random_uuid())"))


@pytest.mark.database
def test_parcel_http_contracts(runtime_settings, parcel_data):
    data = parcel_data

    class VerifiedSyntheticPrincipal:
        def verify(self, token):
            return caller(data["actors"][0])

        def close(self):
            pass

    body = dict(
        parcelId=str(uuid4()),
        operationId=str(uuid4()),
        expectedVersion="0",
        jurisdictionId=str(data["jurisdiction"]),
        policyVersionId=str(data["policy"]),
        manifestId=str(data["manifest"]),
        geometry=polygon(),
    )
    with TestClient(create_app(runtime_settings, verifier=VerifiedSyntheticPrincipal())) as client:
        assert client.post("/api/v1/parcels", json=body).status_code == 401
        client.headers["Authorization"] = "Bearer synthetic"
        created = client.post("/api/v1/parcels", json=body)
        assert created.status_code == 201, created.text
        assert (
            client.get("/api/v1/parcels/" + body["parcelId"]).json()["data"]["geometry"]
            == polygon()
        )
        invalid = body | {"geometry": polygon(300)}
        assert client.post("/api/v1/parcels", json=invalid).status_code == 422
        assert (
            client.request(
                "DELETE", "/api/v1/parcels/" + body["parcelId"], content=b"x" * 16385
            ).status_code
            == 413
        )
