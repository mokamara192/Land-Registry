"""Registration acceptance against an isolated database and restricted runtime functions.

Only test setup writes synthetic provider/survey metadata as an administrator. These
fixtures do not prove real object bytes, signatures, survey accuracy or legal policy.
"""

import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from uuid import uuid4

import psycopg
import pytest
from conftest import insert
from conftest import seeded as seed_basics
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from test_identity_changes import caller, execute
from test_parcels import command as parcel_command
from test_parcels import parcel_data

from app.infrastructure.database import Database
from app.main import create_app
from app.modules.registration.models import Submission

pytestmark = pytest.mark.database


@pytest.fixture(scope="session")
def registration_database_name(dev):
    # Separate from Phase 7's deliberately unsupported accepted-record fixture.
    name = "dlrbvp_test_" + uuid4().hex[:16]
    dev.create_database(name)
    dev.migrate(name)
    dev.private_file(
        dev.RUNTIME / (name + ".json"), json.dumps({"database": name, "purpose": "registration"})
    )
    return name


@pytest.fixture
def admin(dev, registration_database_name):
    with psycopg.connect(**dev.connection_options(registration_database_name)) as connection:
        yield connection


@pytest.fixture
def runtime_settings(dev, settings, registration_database_name):
    return settings.model_copy(
        update=dict(
            database_url=type(settings.database_url)(
                dev.database_url(registration_database_name, "dlrbvp_api")
            ),
            context_key_id="dev-v1",
            context_key_file=dev.RUNTIME / "context-key",
        )
    )


@pytest.fixture
def database(runtime_settings):
    value = Database(runtime_settings)
    yield value
    value.close()


def grant(admin, data, actor, code):
    permission = admin.execute("SELECT id FROM iam.permissions WHERE code=%s", (code,)).fetchone()[
        0
    ]
    grant_id, version_id = uuid4(), uuid4()
    insert(admin, "iam.grants", id=grant_id, user_id=actor, lock_version=1)
    admin.execute(
        "INSERT INTO iam.grant_versions(id,grant_id,revision,permission_id,scope_kind,"
        "jurisdiction_id,state,valid_from,valid_until,approved_by,policy_version_id) "
        "VALUES(%s,%s,1,%s,'JURISDICTION',%s,'ACTIVE',clock_timestamp()-interval '1 minute',"
        "clock_timestamp()+interval '1 hour',%s,%s)",
        (version_id, grant_id, permission, data["jurisdiction"], data["actors"][0], data["policy"]),
    )
    admin.execute("UPDATE iam.grants SET current_version_id=%s WHERE id=%s", (version_id, grant_id))
    return grant_id


def fixture_data(admin, seeded, effect="ON_RECORDING", notice_seconds=0, freshness_seconds=3600):
    data = parcel_data.__wrapped__(admin, seeded)
    for _ in range(3):
        person, actor = uuid4(), uuid4()
        insert(admin, "party.parties", id=person, kind="PERSON", lock_version=1)
        insert(admin, "party.persons", party_id=person)
        insert(
            admin,
            "iam.users",
            id=actor,
            issuer="https://issuer.example/realm",
            subject=str(actor),
            principal_kind="HUMAN",
            person_id=person,
            state="ACTIVE",
            authorization_version=1,
        )
        data["actors"].append(actor)
        data["people"].append(person)
    data["party_versions"] = []
    for person in data["people"]:
        version = uuid4()
        insert(
            admin,
            "party.party_versions",
            id=version,
            party_id=person,
            revision=1,
            private_manifest_id=data["manifest"],
            recorded_by=data["actors"][0],
        )
        admin.execute(
            "UPDATE party.parties SET current_version_id=%s WHERE id=%s", (version, person)
        )
        data["party_versions"].append(version)
    permissions = [
        ["registration.intake", "registration.read", "registration.assign"],
        ["registration.review", "registration.read"],
        ["registration.approve", "registration.register", "registration.read"],
        ["survey.capture", "survey.read"],
        ["survey.review"],
        [],
    ]
    for actor, codes in zip(data["actors"], permissions, strict=True):
        for code in codes:
            grant(admin, data, actor, code)
    for kind in ("MALWARE", "TYPE", "INTEGRITY", "AVAILABILITY"):
        insert(
            admin,
            "evidence.document_checks",
            id=uuid4(),
            document_version_id=data["version"],
            check_kind=kind,
            outcome="PASS",
            tool_version="SYNTHETIC_FIXTURE",
            observed_at=datetime.now(UTC),
        )
    tenure = uuid4()
    insert(
        admin, "ref.tenure_types", id=tenure, code=str(tenure), label="SYNTHETIC_ONLY", revision=1
    )
    for srid in (32628, 4326):
        admin.execute(
            "INSERT INTO gis.crs_definitions("
            "srid,is_projected,linear_unit_code,authority_definition,"
            "control_manifest_id,policy_version_id) VALUES(%s,%s,%s,'SYNTHETIC_FIXTURE',%s,%s) "
            "ON CONFLICT DO NOTHING",
            (
                srid,
                srid == 32628,
                "m" if srid == 32628 else "degree",
                data["manifest"],
                data["policy"],
            ),
        )
    transforms = [uuid4(), uuid4()]
    proj, postgis = admin.execute(
        "SELECT public.PostGIS_Proj_Version(),public.PostGIS_Lib_Version()"
    ).fetchone()
    for target, transform in zip((32628, 4326), transforms, strict=True):
        insert(
            admin,
            "gis.transformations",
            id=transform,
            source_srid=32628,
            target_srid=target,
            operation_definition="POSTGIS_ST_TRANSFORM",
            proj_version=proj,
            postgis_version=postgis,
            grid_manifest_id=data["manifest"],
            control_manifest_id=data["manifest"],
            policy_version_id=data["policy"],
        )
    insert(
        admin,
        "workflow.registration_profiles",
        policy_version_id=data["policy"],
        validation_status="SYNTHETIC_ONLY",
        tenure_type_ids=[tenure],
        interest_models=["SOLE", "FRACTIONAL", "UNDIVIDED", "COLLECTIVE"],
        right_kinds=["OWNERSHIP", "LEASE"],
        native_srid=32628,
        analysis_srid=32628,
        analysis_transformation_id=transforms[0],
        search_transformation_id=transforms[1],
        maximum_accuracy_m="0.1",
        freshness_seconds=freshness_seconds,
        notice_seconds=notice_seconds,
        allow_holes=True,
        allow_multipart=True,
        allow_touching=True,
        effect_mode=effect,
        required_external_checks=["IDENTITY", "ENCUMBRANCE"],
    )
    # Distinct synthetic native coordinates per fixture; concurrency tests deliberately reuse one.
    ordinal = admin.execute("SELECT count(*) FROM workflow.registration_profiles").fetchone()[0]
    data.update(tenure=tenure, x=300000 + ordinal * 1000, y=900000)
    admin.commit()
    return data


@pytest.fixture
def data(admin, seeded):
    return fixture_data(admin, seeded)


def details(data, model="SOLE"):
    holders = [
        dict(
            partyId=str(data["people"][5]),
            partyVersionId=str(data["party_versions"][5]),
            capacityCode="HOLDER",
            fractionNumerator=None,
            fractionDenominator=None,
        )
    ]
    if model == "FRACTIONAL":
        holders = [
            dict(
                partyId=str(data["people"][i]),
                partyVersionId=str(data["party_versions"][i]),
                capacityCode="HOLDER",
                fractionNumerator="1",
                fractionDenominator="3",
            )
            for i in (3, 4, 5)
        ]
    if model == "UNDIVIDED":
        holders.append(
            dict(
                partyId=str(data["people"][3]),
                partyVersionId=str(data["party_versions"][3]),
                capacityCode="HOLDER",
                fractionNumerator=None,
                fractionDenominator=None,
            )
        )
    return {
        "rights": [
            dict(
                rightId=str(uuid4()),
                rightKind="OWNERSHIP",
                tenureTypeId=str(data["tenure"]),
                interestModel=model,
                holders=holders,
            )
        ]
    }


def run_command(db, data, actor_index, action, target, payload, operation=None, identity=None):
    return execute(
        db,
        identity or caller(data["actors"][actor_index]),
        "SELECT workflow.registration_mutate("
        ":op,:action,:target,CAST(:p AS jsonb),:manifest,:correlation)",
        dict(
            op=operation or uuid4(),
            action=action,
            target=target,
            p=json.dumps(payload),
            manifest=data["manifest"],
            correlation=uuid4(),
        ),
    )


class Case:
    def __init__(self, db, data, model="SOLE"):
        self.db, self.data, self.id = db, data, uuid4()
        self.parcel = parcel_command(db, data)[0]
        self.details = details(data, model)
        self.creation = dict(
            expectedVersion="0",
            parcelId=str(self.parcel),
            applicantUserId=str(data["actors"][5]),
            policyVersionId=str(data["policy"]),
            expectedParcelVersion="1",
            details=self.details,
        )
        self.creation_operation = uuid4()
        self.result = run_command(
            db, data, 0, "CREATE", self.id, self.creation, self.creation_operation
        )

    def step(self, action, actor=None, **extra):
        if actor is None:
            actor = {
                "SUBMIT": 5,
                "REVISE": 5,
                "WITHDRAW": 5,
                "ASSIGN_REVIEWER": 0,
                "ASSIGN_SURVEY": 1,
                "ACCEPT_SURVEY": 4,
                "APPROVE": 2,
                "REGISTER": 2,
                "REJECT": 2,
                "SUSPEND": 2,
                "RESUME": 2,
                "RESOLVE_OBJECTION": 2,
            }.get(action, 1)
        self.result = run_command(
            self.db,
            self.data,
            actor,
            action,
            self.id,
            {"expectedVersion": self.result["version"]} | extra,
        )
        return self.result


def seed_survey(admin, case, *, accuracy="0.02", x=None):
    data = case.data
    device, signature, version, proposal = (uuid4() for _ in range(4))
    now = datetime.now(UTC)
    survey = case.result["surveyId"]
    insert(
        admin,
        "field.devices",
        id=device,
        user_id=data["actors"][3],
        public_key_evidence_id=data["version"],
        state="ACTIVE",
        key_version=1,
    )
    insert(
        admin,
        "evidence.signatures",
        id=signature,
        manifest_id=data["manifest"],
        signed_document_version_id=data["version"],
        signature_evidence_version_id=data["version"],
        signer_user_id=data["actors"][3],
        key_ref=str(device) + ":1",
        algorithm_code="Ed25519",
        input_sha256=b"x" * 32,
        policy_version_id=data["policy"],
        verified_at=now,
    )
    insert(
        admin,
        "field.survey_versions",
        id=version,
        survey_id=survey,
        revision=1,
        device_id=device,
        surveyed_by=data["actors"][3],
        assignment_version=1,
        manifest_id=data["manifest"],
        signature_id=signature,
        capture_started_at=now,
        capture_ended_at=now,
    )
    x = data["x"] if x is None else x
    admin.execute(
        "INSERT INTO gis.proposed_geometries("
        "id,survey_version_id,source_geom,source_srid,validation_manifest_id) "
        "VALUES(%s,%s,public.ST_MakeEnvelope(%s,%s,%s,%s,32628),32628,%s)",
        (proposal, version, x, data["y"], x + 100, data["y"] + 100, data["manifest"]),
    )
    points = [
        (x, data["y"]),
        (x, data["y"] + 100),
        (x + 100, data["y"] + 100),
        (x + 100, data["y"]),
        (x, data["y"]),
    ]
    for ordinal, (px, py) in enumerate(points, 1):
        insert(
            admin,
            "field.survey_points",
            id=uuid4(),
            survey_version_id=version,
            ordinal=ordinal,
            source_x=px,
            source_y=py,
            source_crs_description="SYNTHETIC_FIXTURE",
            source_srid=32628,
            axis_order="EASTING_NORTHING",
            unit_code="m",
            observed_at=now,
            horizontal_accuracy_m=accuracy,
            instrument_method="SYNTHETIC_FIXTURE",
            source_manifest_id=data["manifest"],
        )
    insert(
        admin,
        "field.survey_documents",
        survey_version_id=version,
        document_version_id=data["version"],
        purpose_code="SYNTHETIC_FIXTURE",
    )
    admin.execute("SELECT foundation.seal_collection('survey_points',%s)", (version,))
    admin.execute("SELECT foundation.seal_collection('survey_documents',%s)", (version,))
    admin.execute("UPDATE field.surveys SET state='SUBMITTED' WHERE id=%s", (survey,))
    admin.commit()
    return dict(surveyVersionId=str(version), proposalId=str(proposal))


def external_checks(admin, case, *, outcome="VERIFIED", expired=False):
    now = datetime.now(UTC)
    for kind in ("IDENTITY", "ENCUMBRANCE"):
        insert(
            admin,
            "workflow.external_checks",
            id=uuid4(),
            case_id=case.id,
            kind=kind,
            source_code="SYNTHETIC_FIXTURE",
            outcome=outcome,
            observed_at=now - timedelta(minutes=2),
            expires_at=now + timedelta(seconds=-1 if expired else 3600),
            manifest_id=case.data["manifest"],
            verified_by=case.data["actors"][1],
            policy_version_id=case.data["policy"],
            application_version_id=case.result["applicationVersionId"],
        )
    admin.commit()


def prepare_case(admin, db, data, *, approved=True, model="SOLE", x=None):
    case = Case(db, data, model)
    case.step("SUBMIT")
    case.step("ASSIGN_REVIEWER", reviewerId=str(data["actors"][1]))
    case.step("ASSIGN_SURVEY", surveyorId=str(data["actors"][3]))
    case.step("ACCEPT_SURVEY", **seed_survey(admin, case, x=x))
    case.step("VERIFY_DOCUMENTS")
    external_checks(admin, case)
    if approved:
        case.step("READY_FOR_APPROVAL")
        case.step("APPROVE")
    return case


def test_full_registration_preserves_history_and_outbox(database, data, admin):
    case = prepare_case(admin, database, data)
    registered = case.step("REGISTER")
    assert registered["state"] == "REGISTERED" and registered["legalEffect"] == "OPERATIVE"
    assert (
        registered["proofStatus"] == "PENDING_PREPARATION"
        and registered["certificateStatus"] == "NOT_PREPARED"
    )
    assert registered["officialNumber"] == "SYNTHETIC-" + str(case.parcel)
    right = admin.execute(
        "SELECT record_head_id,operative_version_id FROM registry.land_rights WHERE parcel_id=%s",
        (case.parcel,),
    ).fetchone()
    assert right[0] == right[1] and right[0]
    assert (
        admin.execute(
            "SELECT count(*) FROM registry.right_effect_events WHERE right_version_id=%s",
            (right[0],),
        ).fetchone()[0]
        == 2
    )
    assert (
        admin.execute(
            "SELECT count(*) FROM foundation.collection_seals "
            "WHERE collection_code='right_holders' AND parent_id=%s",
            (right[0],),
        ).fetchone()[0]
        == 1
    )
    events = admin.execute(
        "SELECT event_name FROM ops.domain_events WHERE aggregate_id IN (%s,%s)",
        (case.parcel, case.details["rights"][0]["rightId"]),
    ).fetchall()
    assert {x[0] for x in events} >= {"ParcelRegistered", "OwnershipRegistered"}
    assert (
        admin.execute(
            "SELECT count(*) FROM ops.jobs j JOIN ops.domain_events e ON e.id=j.domain_event_id "
            "WHERE e.aggregate_id=%s AND j.state='PENDING'",
            (case.parcel,),
        ).fetchone()[0]
        == 2
    )
    assert (
        admin.execute(
            "SELECT count(*) FROM registry.certificates WHERE parcel_id=%s", (case.parcel,)
        ).fetchone()[0]
        == 0
    )
    history = execute(
        database,
        caller(data["actors"][5]),
        "SELECT workflow.registration_history(:id,0,50)",
        dict(id=case.id),
    )
    assert len(history["items"]) == int(registered["version"])
    with pytest.raises(DBAPIError):
        case.step("REVISE", details=details(data))
    with pytest.raises(psycopg.Error), admin.transaction():
        admin.execute(
            "UPDATE workflow.registration_submissions SET details='{}' WHERE case_id=%s", (case.id,)
        )
    with pytest.raises(psycopg.Error), admin.transaction():
        insert(
            admin,
            "registry.ownership_interests",
            id=uuid4(),
            right_version_id=right[0],
            party_id=data["people"][0],
            party_version_id=data["party_versions"][0],
            capacity_code="EXTRA",
            manifest_id=data["manifest"],
        )


@pytest.mark.parametrize("model", ["FRACTIONAL", "UNDIVIDED", "COLLECTIVE"])
def test_holder_models_and_exact_fractions(database, data, admin, model):
    case = prepare_case(admin, database, data, model=model)
    case.step("REGISTER")
    rows = admin.execute(
        "SELECT i.fraction_numerator,i.fraction_denominator FROM registry.ownership_interests i "
        "JOIN registry.right_versions v ON v.id=i.right_version_id WHERE v.right_id=%s",
        (case.details["rights"][0]["rightId"],),
    ).fetchall()
    if model == "FRACTIONAL":
        assert len(rows) == 3 and all(n == 1 and d == 3 for n, d in rows)
    else:
        assert all(n is None and d is None for n, d in rows)


def test_fraction_and_parent_spoofing_rejected(database, data):
    invalid = details(data, "FRACTIONAL")
    invalid["rights"][0]["holders"][0]["fractionDenominator"] = "4"
    with pytest.raises(ValueError):
        Submission.model_validate(invalid)
    case = Case(database, data)
    with pytest.raises(DBAPIError) as error:
        case.step("REVISE", details=invalid)
    assert error.value.orig.sqlstate == "23514"
    invalid = details(data)
    invalid["rights"][0]["holders"][0]["partyVersionId"] = str(data["party_versions"][0])
    with pytest.raises(DBAPIError):
        case.step("REVISE", details=invalid)


def test_parcel_link_replay_and_current_authority(database, data, admin):
    case = Case(database, data)
    assert (
        run_command(database, data, 0, "CREATE", case.id, case.creation, case.creation_operation)
        == case.result
    )
    with pytest.raises(DBAPIError):
        run_command(
            database,
            data,
            0,
            "CREATE",
            case.id,
            case.creation | {"details": details(data)},
            case.creation_operation,
        )
    with pytest.raises(DBAPIError):
        parcel_command(database, data, "RETIRE", case.parcel, {"expectedVersion": "1"})
    with pytest.raises(DBAPIError):
        run_command(database, data, 0, "CREATE", uuid4(), case.creation)
    admin.execute(
        "UPDATE iam.grants SET current_version_id=NULL WHERE user_id=%s", (data["actors"][0],)
    )
    admin.commit()
    with pytest.raises(DBAPIError):
        run_command(database, data, 0, "CREATE", case.id, case.creation, case.creation_operation)


def test_corrections_and_suspension_require_new_review(database, data, admin):
    case = prepare_case(admin, database, data)
    original = case.result["applicationVersionId"]
    case.step("REQUEST_CORRECTION")
    case.step("REVISE", details=details(data, "UNDIVIDED"))
    assert case.result["applicationVersionId"] != original
    case.step("SUBMIT")
    with pytest.raises(DBAPIError):
        case.step("APPROVE")
    case.step("ASSIGN_REVIEWER", reviewerId=str(data["actors"][1]))
    case.step("SUSPEND")
    with pytest.raises(DBAPIError):
        case.step("VERIFY_DOCUMENTS")
    assert case.step("RESUME")["state"] == "UNDER_REVIEW"
    assert (
        admin.execute(
            "SELECT count(*) FROM workflow.application_versions WHERE application_id=%s", (case.id,)
        ).fetchone()[0]
        == 4
    )


@pytest.mark.parametrize("missing", ["survey", "documents", "external", "expired_external"])
def test_incomplete_evidence_cannot_advance(database, data, admin, missing):
    case = Case(database, data)
    case.step("SUBMIT")
    case.step("ASSIGN_REVIEWER", reviewerId=str(data["actors"][1]))
    if missing != "survey":
        case.step("ASSIGN_SURVEY", surveyorId=str(data["actors"][3]))
        case.step("ACCEPT_SURVEY", **seed_survey(admin, case))
    if missing not in {"survey", "documents"}:
        case.step("VERIFY_DOCUMENTS")
    if missing == "expired_external":
        external_checks(admin, case, expired=True)
    with pytest.raises(DBAPIError):
        case.step("READY_FOR_APPROVAL")
    assert (
        admin.execute(
            "SELECT count(*) FROM workflow.decisions WHERE case_id=%s", (case.id,)
        ).fetchone()[0]
        == 0
    )


def test_inaccurate_survey_and_self_acceptance_denied(database, data, admin):
    case = Case(database, data)
    case.step("SUBMIT")
    case.step("ASSIGN_REVIEWER", reviewerId=str(data["actors"][1]))
    case.step("ASSIGN_SURVEY", surveyorId=str(data["actors"][3]))
    survey = seed_survey(admin, case, accuracy="50")
    with pytest.raises(DBAPIError) as rejected:
        case.step("ACCEPT_SURVEY", **survey)
    assert rejected.value.orig.sqlstate == "23514"
    grant(admin, data, data["actors"][3], "survey.review")
    admin.commit()
    with pytest.raises(DBAPIError) as rejected:
        case.step("ACCEPT_SURVEY", actor=3, **survey)
    assert rejected.value.orig.sqlstate == "42501"


def test_canonical_alias_and_revoked_approval_denied(database, data, admin):
    case = prepare_case(admin, database, data, approved=False)
    case.step("READY_FOR_APPROVAL")
    admin.execute(
        "UPDATE iam.users SET person_id=%s WHERE id=%s", (data["people"][0], data["actors"][2])
    )
    admin.commit()
    with pytest.raises(DBAPIError) as rejected:
        case.step("APPROVE")
    assert rejected.value.orig.sqlstate == "42501"
    admin.execute(
        "UPDATE iam.users SET person_id=%s WHERE id=%s", (data["people"][2], data["actors"][2])
    )
    admin.commit()
    case.step("APPROVE")
    admin.execute(
        "UPDATE iam.grants SET current_version_id=NULL WHERE user_id=%s AND id IN "
        "(SELECT v.grant_id FROM iam.grant_versions v JOIN iam.permissions p "
        "ON p.id=v.permission_id WHERE p.code='registration.approve')",
        (data["actors"][2],),
    )
    admin.commit()
    with pytest.raises(DBAPIError):
        case.step("REGISTER")


def test_concurrent_overlapping_registrations_one_wins(database, data, admin):
    first = prepare_case(admin, database, data)
    other = fixture_data(admin, seed_basics.__wrapped__(admin))
    second = prepare_case(admin, database, other, x=data["x"])
    assert other["jurisdiction"] != data["jurisdiction"]
    assert set(other["actors"]).isdisjoint(data["actors"])
    barrier = Barrier(2)

    def register(case):
        barrier.wait(timeout=10)
        try:
            return case.step("REGISTER")["state"]
        except DBAPIError as error:
            return error.orig.sqlstate

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(register, [first, second])) == ["40001", "REGISTERED"]
    assert (
        admin.execute(
            "SELECT count(*) FROM registry.parcels "
            "WHERE id IN (%s,%s) AND record_state='REGISTERED'",
            (first.parcel, second.parcel),
        ).fetchone()[0]
        == 1
    )


def test_http_allowlists_scope_and_readonly_boundary(runtime_settings, database, data):
    class SyntheticVerifier:
        def verify(self, token):
            return caller(data["actors"][int(token)])

        def close(self):
            pass

    case = Case(database, data)
    route = "/api/v1/applications/" + str(case.id)
    with TestClient(create_app(runtime_settings, verifier=SyntheticVerifier())) as client:
        assert client.get(route).status_code == 401
        client.headers["Authorization"] = "Bearer 5"
        response = client.get(route)
        assert response.status_code == 200, response.text
        assert response.json()["data"]["submission"]["details"] == case.details
        assert client.get(route + "/versions/1").status_code == 200
        client.headers["Authorization"] = "Bearer 3"
        assert client.get(route).status_code == 403
        client.headers["Authorization"] = "Bearer 5"
        assert (
            client.post(
                route + "/commands",
                json=dict(
                    action="REGISTER",
                    operationId=str(uuid4()),
                    expectedVersion="1",
                    manifestId=str(data["manifest"]),
                    verified=True,
                ),
            ).status_code
            == 422
        )
    for statement in (
        "SET ROLE dlrbvp_registration",
        "UPDATE workflow.cases SET state_code='REGISTERED'",
        "SELECT workflow.registration_record("
        "gen_random_uuid(),gen_random_uuid(),gen_random_uuid(),gen_random_uuid())",
    ):
        with database.engine.begin() as connection, pytest.raises(DBAPIError):
            connection.execute(text(statement))


def test_pending_legal_effect_keeps_operative_pointer_empty(database, admin, seeded):
    data = fixture_data(admin, seeded, effect="RECORDED_PENDING")
    case = prepare_case(admin, database, data)
    assert case.step("REGISTER")["legalEffect"] == "PENDING_EFFECT"
    head, operative = admin.execute(
        "SELECT record_head_id,operative_version_id FROM registry.land_rights WHERE parcel_id=%s",
        (case.parcel,),
    ).fetchone()
    assert head and operative is None


def test_notice_interval_objection_and_independent_clearance(database, admin, seeded):
    data = fixture_data(admin, seeded, notice_seconds=1)
    case = prepare_case(admin, database, data, approved=False)
    with pytest.raises(DBAPIError):
        case.step("READY_FOR_APPROVAL")
    case.step("PUBLISH_NOTICE", documentVersionId=str(data["version"]))
    with pytest.raises(DBAPIError):
        case.step("READY_FOR_APPROVAL")
    objection = case.step("RECORD_OBJECTION", partyId=str(data["people"][0]))["objectionId"]
    time.sleep(1.1)  # A one-second synthetic profile, not a legal notice period.
    with pytest.raises(DBAPIError):
        case.step("READY_FOR_APPROVAL")
    with pytest.raises(DBAPIError):
        case.step("RESOLVE_OBJECTION", actor=1, objectionId=objection, outcome="CLEARED")
    case.step("RESOLVE_OBJECTION", objectionId=objection, outcome="CLEARED")
    case.step("READY_FOR_APPROVAL")
    case.step("APPROVE")
    # A newly received objection invalidates an already issued approval.
    objection = case.step("RECORD_OBJECTION", partyId=str(data["people"][0]))["objectionId"]
    with pytest.raises(DBAPIError):
        case.step("REGISTER")
    case.step("RESOLVE_OBJECTION", objectionId=objection, outcome="CORRECTION_REQUIRED")
    assert case.result["state"] == "CORRECTION_REQUIRED"
    with pytest.raises(DBAPIError):
        case.step("APPROVE")


@pytest.mark.parametrize("invalid", ["hold", "integrity", "device", "capture_grant"])
def test_registration_rechecks_evidence_and_survey_authority(database, data, admin, invalid):
    case = prepare_case(admin, database, data)
    if invalid in {"hold", "integrity"}:
        insert(
            admin,
            "evidence.document_checks",
            id=uuid4(),
            document_version_id=data["version"],
            check_kind="INCIDENT_HOLD" if invalid == "hold" else "INTEGRITY",
            outcome="HELD" if invalid == "hold" else "FAIL",
            tool_version="SYNTHETIC_FIXTURE",
            observed_at=datetime.now(UTC),
        )
    elif invalid == "device":
        admin.execute(
            "UPDATE field.devices SET state='REVOKED' WHERE user_id=%s", (data["actors"][3],)
        )
    else:
        admin.execute(
            "UPDATE iam.grants SET current_version_id=NULL WHERE user_id=%s", (data["actors"][3],)
        )
    admin.commit()
    with pytest.raises(DBAPIError):
        case.step("REGISTER")
    assert admin.execute(
        "SELECT record_state,current_boundary_id FROM registry.parcels WHERE id=%s", (case.parcel,)
    ).fetchone() == ("PROVISIONAL", None)
    assert (
        admin.execute(
            "SELECT count(*) FROM registry.land_rights WHERE parcel_id=%s", (case.parcel,)
        ).fetchone()[0]
        == 0
    )


def test_terminal_withdraw_rejection_and_stale_command(database, data):
    withdrawn = Case(database, data)
    assert withdrawn.step("WITHDRAW")["state"] == "CANCELLED"
    with pytest.raises(DBAPIError):
        withdrawn.step("SUBMIT")
    rejected = Case(database, data)
    rejected.step("SUBMIT")
    with pytest.raises(DBAPIError):
        run_command(database, data, 2, "REJECT", rejected.id, {"expectedVersion": "1"})
    assert rejected.step("REJECT")["state"] == "REJECTED"
    with pytest.raises(DBAPIError):
        rejected.step("REVISE", details=details(data))


def test_stale_evidence_blocks_submission(database, admin, seeded):
    data = fixture_data(admin, seeded, freshness_seconds=1)
    case = Case(database, data)
    time.sleep(1.1)
    with pytest.raises(DBAPIError) as denied:
        case.step("SUBMIT")
    assert denied.value.orig.sqlstate == "23514"


def test_registration_requires_recent_mfa_and_development_key(database, data, admin):
    case = Case(database, data)
    for identity in (
        caller(data["actors"][5], methods=("pwd",)),
        caller(data["actors"][5], assurance_at=int(time.time()) - 600),
    ):
        with pytest.raises(DBAPIError) as denied:
            run_command(
                database,
                data,
                5,
                "SUBMIT",
                case.id,
                {"expectedVersion": case.result["version"]},
                identity=identity,
            )
        assert denied.value.orig.sqlstate == "42501"
    admin.execute(
        "UPDATE foundation.context_keys SET environment_code='production' WHERE key_id='dev-v1'"
    )
    admin.commit()
    try:
        with pytest.raises(DBAPIError):
            case.step("SUBMIT")
    finally:
        admin.execute(
            "UPDATE foundation.context_keys SET environment_code='development' "
            "WHERE key_id='dev-v1'"
        )
        admin.commit()


def test_late_failure_rolls_back_boundary_rights_effects_and_outbox(database, data, admin):
    first = prepare_case(admin, database, data)
    first.step("REGISTER")
    second = prepare_case(admin, database, data, x=data["x"] + 200)
    # Reserve a proposed right UUID elsewhere after approval: the unique-key check happens
    # after the function attempted its boundary/parcel/event writes, so rollback is material.
    insert(
        admin,
        "registry.land_rights",
        id=second.details["rights"][0]["rightId"],
        parcel_id=first.parcel,
        right_kind="LEASE",
        lock_version=1,
    )
    admin.commit()
    with pytest.raises(DBAPIError) as denied:
        second.step("REGISTER")
    assert denied.value.orig.sqlstate == "23505"
    assert admin.execute(
        "SELECT record_state,current_boundary_id FROM registry.parcels WHERE id=%s",
        (second.parcel,),
    ).fetchone() == ("PROVISIONAL", None)
    assert (
        admin.execute(
            "SELECT count(*) FROM gis.boundary_versions WHERE parcel_id=%s", (second.parcel,)
        ).fetchone()[0]
        == 0
    )
    assert (
        admin.execute(
            "SELECT count(*) FROM ops.domain_events "
            "WHERE aggregate_id=%s AND event_name='ParcelRegistered'",
            (second.parcel,),
        ).fetchone()[0]
        == 0
    )
    assert (
        admin.execute("SELECT state_code FROM workflow.cases WHERE id=%s", (second.id,)).fetchone()[
            0
        ]
        == "APPROVED"
    )
