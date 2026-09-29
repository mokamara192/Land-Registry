"""Real PostGIS/RLS and Ed25519; memory S3/scanner doubles are explicitly test-only."""

import base64
import hashlib
import io
import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from uuid import UUID, uuid4

import jwt
import pytest
import test_registration as registration
from conftest import insert
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from PIL import Image
from test_identity_changes import caller

from app.core.errors import ServiceError
from app.modules.field import models as m
from app.modules.field.evidence import Evidence
from app.modules.field.service import FieldService, encoded

pytestmark = pytest.mark.database
Case = registration.Case
admin = registration.admin
data = registration.data
database = registration.database
registration_database_name = registration.registration_database_name
runtime_settings = registration.runtime_settings


class MemoryS3:
    def __init__(self):
        self.objects = {}

    def get_bucket_versioning(self, **kwargs):
        return {"Status": "Enabled"}

    def put_object(self, *, Bucket, Key, Body, **kwargs):
        version = str(uuid4())
        self.objects[(Bucket, Key, version)] = Body
        return {"VersionId": version}

    def get_object(self, *, Bucket, Key, VersionId):
        return {"Body": io.BytesIO(self.objects[(Bucket, Key, VersionId)])}


@pytest.fixture
def field(admin, database, data):
    insert(
        admin,
        "field.mobile_profiles",
        policy_version_id=data["policy"],
        validation_status="SYNTHETIC_ONLY",
        offline_seconds=3600,
    )
    admin.commit()
    case = Case(database, data)
    case.step("SUBMIT")
    case.step("ASSIGN_REVIEWER", reviewerId=str(data["actors"][1]))
    case.step("ASSIGN_SURVEY", surveyorId=str(data["actors"][3]))
    evidence = Evidence.__new__(Evidence)
    evidence.s3, evidence.bucket = MemoryS3(), "private-test"
    evidence.key, evidence.signing = AESGCM(secrets.token_bytes(32)), Ed25519PrivateKey.generate()
    evidence.scan = lambda raw: "TEST_ONLY_SCANNER_DOUBLE"
    service = FieldService(database, evidence)
    private = Ed25519PrivateKey.generate()
    public = base64.b64encode(private.public_key().public_bytes_raw()).decode()
    identity = caller(data["actors"][3])
    challenge = service.challenge(identity, m.DeviceChallenge(publicKey=public))
    enrollment = m.DeviceEnrollment(
        challengeId=challenge["challengeId"],
        publicKey=public,
        signature=base64.b64encode(private.sign(challenge["bytes"].encode())).decode(),
    )
    device = service.enroll(identity, enrollment, str(uuid4()))
    assignment = service.execute(identity, "ASSIGNMENTS", {})["assignments"][0]
    body = m.GrantRequest(
        deviceId=device["deviceId"], assignmentVersion=assignment["assignmentVersion"]
    )
    grant = service.grant(identity, assignment["surveyId"], body, str(uuid4()))
    claims = jwt.decode(
        grant["token"],
        evidence.signing.public_key(),
        algorithms=["EdDSA"],
        audience="sl-dlrbvp-mobile-offline",
        issuer="sl-dlrbvp-offline",
    )
    return dict(
        service=service,
        evidence=evidence,
        identity=identity,
        data=data,
        case=case,
        private=private,
        public=public,
        enrollment=enrollment,
        device=device,
        assignment=assignment,
        grant=claims,
    )


def upload(field):
    image = io.BytesIO()
    Image.new("RGB", (8, 8), "green").save(image, format="JPEG")
    raw = image.getvalue()
    body = dict(
        fileId=str(uuid4()),
        sha256=hashlib.sha256(raw).hexdigest(),
        byteLength=str(len(raw)),
        mediaType="image/jpeg",
        purpose="PHOTO",
    )
    payload = body | dict(
        deviceId=field["device"]["deviceId"],
        surveyId=field["assignment"]["surveyId"],
        assignmentVersion=field["assignment"]["assignmentVersion"],
    )
    service, identity = field["service"], field["identity"]
    state = service.execute(identity, "UPLOAD_START", payload)
    service.chunk(identity, state["uploadId"], 0, raw, body["sha256"])
    service.complete_upload(identity, state["uploadId"], str(uuid4()))
    return body, payload, state, raw


def submission(field, attachments=None, **changes):
    now = datetime.now(UTC).isoformat()
    points = [
        dict(
            id=str(uuid4()),
            x=x,
            y=y,
            z=None,
            sourceSrid=4326,
            sourceCrs="WGS 84",
            axes="LONGITUDE_LATITUDE",
            unit="degree",
            verticalDatum=None,
            accuracyM="5",
            method="PHONE_GNSS",
            observedAt=now,
            role="OBSERVATION",
        )
        for x, y in (("-13.20", "8.30"), ("-13.19", "8.30"), ("-13.20", "8.31"))
    ]
    points.append(
        points[0] | dict(id=str(uuid4()), role="RING_CLOSURE", method="DERIVED_RING_CLOSURE")
    )
    manifest = (
        dict(
            schema="SL-DLRBVP_SURVEY_V1",
            operationId=str(uuid4()),
            principalId=str(field["data"]["actors"][3]),
            deviceId=field["device"]["deviceId"],
            keyVersion="1",
            surveyId=field["assignment"]["surveyId"],
            assignmentVersion=field["assignment"]["assignmentVersion"],
            policyVersionId=str(field["data"]["policy"]),
            baseVersionId=None,
            offlineGrantIds=[field["grant"]["jti"]],
            capturedFrom=now,
            capturedUntil=now,
            points=points,
            attachments=attachments or [],
            notes="Preserved observations",
            landmarks="",
            neighboringParcels="",
        )
        | changes
    )
    raw = encoded(manifest)
    return m.Submission(
        manifest=raw,
        signature=base64.b64encode(
            field["private"].sign(b"SL-DLRBVP:SURVEY:v1\n" + raw.encode())
        ).decode(),
    )


def test_actual_signature_intake_receipt_history_and_preserved_boundary(field, admin):
    body, _, _, _ = upload(field)
    request = submission(field, [body])
    service, identity = field["service"], field["identity"]
    received = service.submit(identity, request, str(uuid4()))
    assert received["state"] == "ACCEPTED"
    assert service.submit(identity, request, str(uuid4())) == received
    assert (
        service.execute(identity, "RECEIPT", {"operationId": received["operationId"]}) == received
    )
    row = admin.execute(
        "SELECT submitted_version_id,accepted_version_id,state,sync_sequence "
        "FROM field.surveys WHERE id=%s",
        (received["surveyId"],),
    ).fetchone()
    assert row == (UUID(received["versionId"]), None, "SUBMITTED", 1)
    assert (
        admin.execute(
            "SELECT current_boundary_id FROM registry.parcels WHERE id=%s", (field["case"].parcel,)
        ).fetchone()[0]
        is None
    )
    assert (
        admin.execute(
            "SELECT count(*) FROM foundation.collection_seals WHERE parent_id=%s "
            "AND collection_code IN ('survey_points','survey_documents')",
            (received["versionId"],),
        ).fetchone()[0]
        == 2
    )
    assert (
        admin.execute(
            "SELECT count(*) FROM evidence.signatures WHERE signer_user_id=%s "
            "AND algorithm_code='Ed25519'",
            (field["data"]["actors"][3],),
        ).fetchone()[0]
        == 1
    )


def test_conflict_preserves_candidate_and_cursor_receipt(field, admin):
    first = field["service"].submit(field["identity"], submission(field), str(uuid4()))
    second = field["service"].submit(field["identity"], submission(field), str(uuid4()))
    assert second["state"] == "CONFLICT" and second["serverVersionId"] == first["versionId"]
    assert (
        admin.execute(
            "SELECT count(*) FROM field.sync_conflicts WHERE submitted_manifest_id IN ("
            "SELECT submitted_manifest_id FROM field.sync_operations WHERE survey_id=%s)",
            (first["surveyId"],),
        ).fetchone()[0]
        == 1
    )
    scope = dict(
        surveyId=first["surveyId"],
        deviceId=field["device"]["deviceId"],
        assignmentVersion=field["assignment"]["assignmentVersion"],
        cursor=None,
    )
    snapshot = field["service"].execute(field["identity"], "DELTA", scope)
    assert snapshot["snapshotRequired"] and len(snapshot["changes"]) == 2
    delta = field["service"].execute(
        field["identity"], "DELTA", scope | dict(cursor=snapshot["cursor"])
    )
    assert not delta["snapshotRequired"] and delta["changes"] == []


def test_signature_or_signed_byte_tampering_never_commits(field, admin):
    request = submission(field)
    with pytest.raises(InvalidSignature):
        field["service"].submit(
            field["identity"],
            request.model_copy(
                update={"manifest": request.manifest.replace("Preserved", "Altered")}
            ),
            str(uuid4()),
        )
    assert (
        admin.execute(
            "SELECT count(*) FROM field.survey_versions WHERE survey_id=%s",
            (field["assignment"]["surveyId"],),
        ).fetchone()[0]
        == 0
    )


def test_client_cannot_mint_provider_observation_or_use_internal_helpers(field):
    with pytest.raises(ServiceError) as denied:
        field["service"].execute(
            field["identity"],
            "ENROLL",
            {
                "challengeId": str(field["enrollment"].challengeId),
                "publicKey": field["public"],
                "object": {},
                "correlationId": str(uuid4()),
            },
        )
    assert denied.value.status == 403


def test_revoked_device_blocks_replay(field, admin):
    receipt = field["service"].submit(field["identity"], submission(field), str(uuid4()))
    admin.execute(
        "UPDATE field.devices SET state='REVOKED' WHERE id=%s", (field["device"]["deviceId"],)
    )
    admin.commit()
    with pytest.raises(ServiceError) as denied:
        field["service"].execute(
            field["identity"], "RECEIPT", {"operationId": receipt["operationId"]}
        )
    assert denied.value.status == 403


def test_wrong_grant_scope_is_rejected(field):
    request = submission(field, offlineGrantIds=[str(uuid4())])
    with pytest.raises(ServiceError) as denied:
        field["service"].submit(field["identity"], request, str(uuid4()))
    assert denied.value.status == 403


def test_reassignment_preserves_previous_intake_and_denies_old_receipt(field, admin):
    receipt = field["service"].submit(field["identity"], submission(field), str(uuid4()))
    field["case"].step("ASSIGN_SURVEY", surveyorId=str(field["data"]["actors"][3]))
    with pytest.raises(ServiceError) as denied:
        field["service"].execute(
            field["identity"], "RECEIPT", {"operationId": receipt["operationId"]}
        )
    assert denied.value.status == 403
    assert (
        admin.execute(
            "SELECT count(*) FROM field.survey_versions WHERE id=%s", (receipt["versionId"],)
        ).fetchone()[0]
        == 1
    )


def test_capture_before_grant_is_denied(field):
    with pytest.raises(ServiceError) as denied:
        field["service"].submit(
            field["identity"], submission(field, capturedFrom="2020-01-01T00:00:00Z"), str(uuid4())
        )
    assert denied.value.status == 403


def test_expired_upload_lease_resumes_exact_chunks_under_fresh_scope(field, admin):
    body, payload, _, raw = upload(field)
    payload = payload | {"fileId": str(uuid4())}
    service, identity = field["service"], field["identity"]
    state = service.execute(identity, "UPLOAD_START", payload)
    service.chunk(identity, state["uploadId"], 0, raw, body["sha256"])
    admin.execute(
        "UPDATE evidence.upload_sessions SET expires_at=clock_timestamp()-interval '1 day' "
        "WHERE id=%s",
        (state["uploadId"],),
    )
    admin.commit()
    resumed = service.execute(identity, "UPLOAD_START", payload)
    assert resumed["uploadId"] == state["uploadId"]
    assert resumed["completedLength"] == str(len(raw))
    assert (
        service.complete_upload(identity, state["uploadId"], str(uuid4()))["state"] == "FINALIZED"
    )
    assert (
        admin.execute(
            "SELECT count(*) FROM ops.audit_entries WHERE action_code='UPLOAD_LEASE_RENEWED' "
            "AND resource_id=%s",
            (field["assignment"]["surveyId"],),
        ).fetchone()[0]
        == 1
    )


def test_delta_pages_are_bounded_and_cursor_scope_is_enforced(field, admin):
    survey = field["assignment"]["surveyId"]
    admin.execute(
        "INSERT INTO field.sync_changes(survey_id,sequence,change_kind,manifest_id) "
        "SELECT %s,i,'RECEIPT',%s FROM generate_series(1,101) i",
        (survey, field["data"]["manifest"]),
    )
    admin.execute("UPDATE field.surveys SET sync_sequence=101 WHERE id=%s", (survey,))
    admin.commit()
    request = dict(
        surveyId=survey,
        deviceId=field["device"]["deviceId"],
        assignmentVersion=field["assignment"]["assignmentVersion"],
    )
    first = field["service"].execute(field["identity"], "DELTA", request)
    assert len(first["changes"]) == 100 and first["hasMore"]
    second = field["service"].execute(
        field["identity"], "DELTA", request | {"cursor": first["cursor"]}
    )
    assert len(second["changes"]) == 1 and not second["hasMore"]
    with pytest.raises(ServiceError) as denied:
        field["service"].execute(field["identity"], "DELTA", request | {"cursor": str(uuid4())})
    assert denied.value.status == 403


def test_resumable_upload_exact_replay_and_encrypted_storage(field):
    body, payload, state, raw = upload(field)
    assert (
        field["service"].execute(field["identity"], "UPLOAD_START", payload)["state"] == "FINALIZED"
    )
    assert all(raw not in value for value in field["evidence"].s3.objects.values())
    with pytest.raises(ServiceError):
        field["service"].execute(field["identity"], "UPLOAD_START", payload | {"sha256": "f" * 64})
    with pytest.raises(ValueError):
        field["service"].chunk(field["identity"], state["uploadId"], 0, b"altered", body["sha256"])


def test_scanner_failure_leaves_upload_quarantined(field, admin):
    field["evidence"].scan = lambda raw: (_ for _ in ()).throw(
        ServiceError(409, "QUARANTINED", "test scanner failure")
    )
    with pytest.raises(ServiceError):
        upload(field)
    states = admin.execute(
        "SELECT u.state FROM evidence.upload_sessions u JOIN field.mobile_uploads m "
        "ON m.upload_id=u.id WHERE m.survey_id=%s",
        (field["assignment"]["surveyId"],),
    ).fetchall()
    assert states == [("QUARANTINED",)]


def test_concurrent_same_operation_has_one_version_and_stable_receipt(field, admin):
    body = submission(field)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(
            pool.map(
                lambda _: field["service"].submit(field["identity"], body, str(uuid4())), range(2)
            )
        )
    assert results[0] == results[1]
    assert (
        admin.execute(
            "SELECT count(*) FROM field.survey_versions WHERE survey_id=%s",
            (field["assignment"]["surveyId"],),
        ).fetchone()[0]
        == 1
    )


def test_manifest_duplicate_members_unknown_fields_and_path_injection_rejected(field):
    value = submission(field).manifest
    with pytest.raises(ValueError):
        m.exact_manifest(value[:-1] + ',"schema":"SL-DLRBVP_SURVEY_V1"}')
    with pytest.raises(ValueError):
        m.exact_manifest(value[:-1] + ',"verified":true}')
    with pytest.raises(ValueError):
        m.Attachment(
            fileId=uuid4(),
            sha256="0" * 64,
            byteLength="1",
            mediaType="image/jpeg",
            purpose="PHOTO",
            objectKey="private/other-user",
        )
