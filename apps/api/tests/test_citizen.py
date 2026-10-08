"""Citizen projection acceptance against an isolated database and restricted functions.

Certificate rows below are synthetic administrator fixtures: they prove scoping,
disclosure bounds and verification-record retention, not real issuance, signatures,
proof or legal effect.
"""

import re
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from conftest import insert
from sqlalchemy.exc import DBAPIError
from test_identity_changes import caller, execute
from test_registration import Case, prepare_case
from test_registration import admin, data, database, fixture_data, runtime_settings  # noqa: F401
from test_registration import registration_database_name  # noqa: F401

from app.modules.citizen.models import NOTIFICATION_CURSOR_PATTERN

pytestmark = pytest.mark.database


def own_case(admin, database, data, x=None):
    case = prepare_case(admin, database, data, x=x)
    case.step("REGISTER")
    return case


def test_applications_properties_and_certificates_scope_to_the_applicant(database, data, admin):
    case = own_case(admin, database, data)
    applicant, officer = data["actors"][5], data["actors"][1]

    applications = execute(
        database, caller(applicant), "SELECT citizen.applications(NULL,25)", {}
    )
    assert [item["caseId"] for item in applications["items"]] == [str(case.id)]
    summary = applications["items"][0]
    assert summary["state"] == "REGISTERED" and summary["syntheticOnly"] is True
    assert summary["legalEffect"] == "OPERATIVE"
    assert summary["certificateStatus"] == "NOT_PREPARED"
    assert applications["hasMore"] is False and applications["nextCursor"] is None

    properties = execute(database, caller(applicant), "SELECT citizen.properties(NULL,25)", {})
    assert len(properties["items"]) == 1
    entry = properties["items"][0]
    assert entry["parcelId"] == str(case.parcel)
    assert entry["officialNumber"] == "SYNTHETIC-" + str(case.parcel)
    assert entry["recordState"] == "REGISTERED" and entry["legalEffect"] == "OPERATIVE"
    assert entry["rightKind"] == "OWNERSHIP" and entry["interestModel"] == "SOLE"
    assert entry["capacityCode"] == "HOLDER"
    assert entry["fractionNumerator"] is None and entry["fractionDenominator"] is None
    assert entry["tenureTypeLabel"] == "SYNTHETIC_ONLY"

    certificates = execute(
        database, caller(applicant), "SELECT citizen.certificates(NULL,25)", {}
    )
    assert certificates["items"] == [] and certificates["hasMore"] is False

    # An unrelated officer learns nothing about this applicant's records.
    for statement in (
        "SELECT citizen.applications(NULL,25)",
        "SELECT citizen.properties(NULL,25)",
        "SELECT citizen.certificates(NULL,25)",
        "SELECT citizen.notifications(NULL,NULL,25)",
    ):
        other = execute(database, caller(officer), statement, {})
        assert other["items"] == []


def test_service_principals_and_invalid_pages_are_denied(database, data, seeded):
    with pytest.raises(DBAPIError) as denied:
        execute(database, caller(seeded["user"]), "SELECT citizen.applications(NULL,25)", {})
    assert denied.value.orig.sqlstate == "42501"
    with pytest.raises(DBAPIError) as denied:
        execute(database, caller(data["actors"][5]), "SELECT citizen.properties(NULL,51)", {})
    assert denied.value.orig.sqlstate == "22023"
    with pytest.raises(DBAPIError) as denied:
        execute(database, caller(data["actors"][5]), "SELECT citizen.notifications(NULL,NULL,0)", {})
    assert denied.value.orig.sqlstate == "22023"


def test_notification_feed_is_derived_ordered_and_cursor_paged(database, data, admin):
    case = own_case(admin, database, data)
    applicant, officer = data["actors"][5], data["actors"][1]

    first = execute(
        database, caller(applicant), "SELECT citizen.notifications(NULL,NULL,3)", {}
    )
    assert len(first["items"]) == 3 and first["hasMore"] is True
    stamps = [item["recordedAt"] for item in first["items"]]
    assert stamps == sorted(stamps, reverse=True)
    assert all(item["caseId"] == str(case.id) for item in first["items"])
    assert all(item["reference"] for item in first["items"])
    assert first["items"][0]["toState"] is not None
    assert re.fullmatch(NOTIFICATION_CURSOR_PATTERN, first["nextCursor"])

    seen = {item["id"] for item in first["items"]}
    cursor = first["nextCursor"]
    pages = 0
    while cursor and pages < 10:
        page = execute(
            database,
            caller(applicant),
            "SELECT citizen.notifications(:at,:ident,3)",
            at=datetime.fromisoformat(cursor[:27]),
            ident=UUID(cursor[28:]),
        )
        assert not ({item["id"] for item in page["items"]} & seen)
        seen.update(item["id"] for item in page["items"])
        cursor = page["nextCursor"]
        pages += 1
    assert cursor is None
    assert execute(database, caller(officer), "SELECT citizen.notifications(NULL,NULL,25)", {})[
        "items"
    ] == []


def test_application_and_property_pages_advance_by_cursor(database, data, admin):
    first = own_case(admin, database, data)
    second = own_case(admin, database, data, x=data["x"] + 500)
    applicant = caller(data["actors"][5])

    page_one = execute(database, applicant, "SELECT citizen.applications(NULL,1)", {})
    assert len(page_one["items"]) == 1 and page_one["hasMore"] is True
    page_two = execute(
        database, applicant, "SELECT citizen.applications(:cursor,1)", cursor=UUID(page_one["nextCursor"])
    )
    assert page_two["hasMore"] is False and page_two["nextCursor"] is None
    assert {item["caseId"] for item in page_one["items"] + page_two["items"]} == {
        str(first.id),
        str(second.id),
    }

    property_one = execute(database, applicant, "SELECT citizen.properties(NULL,1)", {})
    assert len(property_one["items"]) == 1 and property_one["hasMore"] is True
    property_two = execute(
        database,
        applicant,
        "SELECT citizen.properties(:cursor,1)",
        cursor=UUID(property_one["nextCursor"]),
    )
    assert property_two["hasMore"] is False
    assert {item["parcelId"] for item in property_one["items"] + property_two["items"]} == {
        str(first.parcel),
        str(second.parcel),
    }


def seed_certificate(admin, data, case, *, reference, number, issued):
    """Administrator-only synthetic certificate; never a claim of real issuance."""
    now = datetime.now(UTC)
    approval = admin.execute(
        "SELECT approval_id FROM workflow.registration_cases WHERE case_id=%s", (case.id,)
    ).fetchone()[0]
    right_id, version_id = admin.execute(
        "SELECT id,record_head_id FROM registry.land_rights WHERE parcel_id=%s", (case.parcel,)
    ).fetchone()
    certificate = uuid4()
    insert(
        admin,
        "registry.certificates",
        id=certificate,
        parcel_id=case.parcel,
        case_id=case.id,
        verification_reference=reference,
        official_number=number,
        preparation_state="PREPARED" if issued else "AUTHORIZED",
        template_document_version_id=data["version"],
        issuance_decision_id=approval,
        lock_version=1,
    )
    insert(
        admin,
        "registry.certificate_rights",
        certificate_id=certificate,
        parcel_id=case.parcel,
        right_id=right_id,
        right_version_id=version_id,
    )
    lifecycle = None
    if issued:
        signature = uuid4()
        insert(
            admin,
            "evidence.signatures",
            id=signature,
            manifest_id=data["manifest"],
            signed_document_version_id=data["version"],
            signature_evidence_version_id=data["version"],
            signer_user_id=data["actors"][2],
            key_ref="synthetic-certificate:1",
            algorithm_code="Ed25519",
            input_sha256=b"x" * 32,
            policy_version_id=data["policy"],
            verified_at=now,
        )
        lifecycle = uuid4()
        insert(
            admin,
            "registry.certificate_lifecycle_events",
            id=lifecycle,
            certificate_id=certificate,
            sequence=1,
            kind="CertificateIssued",
            resulting_state="VALID",
            decision_id=approval,
            manifest_id=data["manifest"],
            effective_at=now,
        )
        admin.execute(
            "UPDATE registry.certificates SET current_lifecycle_event_id=%s,"
            "signed_document_version_id=%s,signature_id=%s,issued_at=%s,published_at=%s "
            "WHERE id=%s",
            (lifecycle, data["version"], signature, now, now, certificate),
        )
    admin.commit()
    return dict(certificate=certificate, lifecycle=lifecycle, approval=approval)


def test_certificate_listing_and_verification_disclose_only_approved_fields(
    database, data, admin
):
    case = own_case(admin, database, data)
    applicant, officer = data["actors"][5], data["actors"][1]
    issued_reference, pending_reference = uuid4(), uuid4()
    seed_certificate(
        admin, data, case, reference=issued_reference, number="SYNTHETIC-CERT-0001", issued=True
    )
    seed_certificate(
        admin, data, case, reference=pending_reference, number=None, issued=False
    )

    certificates = execute(
        database, caller(applicant), "SELECT citizen.certificates(NULL,25)", {}
    )
    assert len(certificates["items"]) == 1
    certificate = certificates["items"][0]
    assert certificate["verificationReference"] == str(issued_reference)
    assert certificate["lifecycleState"] == "VALID"
    assert certificate["certificateNumber"] == "SYNTHETIC-CERT-0001"
    assert certificate["syntheticOnly"] is True
    # The reviewing officer is not a holder and sees no certificate.
    assert execute(database, caller(officer), "SELECT citizen.certificates(NULL,25)", {})[
        "items"
    ] == []

    before = database.engine.connect()
    unknown_before = before.execute("SELECT count(*) FROM registry.verification_records").scalar_one()
    before.close()
    missing = execute(
        database, caller(applicant), "SELECT citizen.verify(:reference,:correlation)",
        reference=uuid4(), correlation=uuid4(),
    )
    assert missing["outcome"] == "NOT_FOUND"
    check = database.engine.connect()
    assert check.execute("SELECT count(*) FROM registry.verification_records").scalar_one() == unknown_before
    check.close()

    allowed = {
        "reference", "outcome", "certificateNumber", "preparationState", "lifecycleState",
        "issuedAt", "publishedAt", "proofCheckedAt", "syntheticOnly",
    }
    verified = execute(
        database, caller(applicant), "SELECT citizen.verify(:reference,:correlation)",
        reference=issued_reference, correlation=uuid4(),
    )
    assert set(verified) == allowed
    assert verified["outcome"] == "VERIFIED" and verified["lifecycleState"] == "VALID"
    assert verified["proofCheckedAt"] is None  # No ledger or document proof is claimed.
    assert verified["certificateNumber"] == "SYNTHETIC-CERT-0001"
    # A published certificate is disclosable to any authenticated citizen.
    observed = execute(
        database, caller(officer), "SELECT citizen.verify(:reference,:correlation)",
        reference=issued_reference, correlation=uuid4(),
    )
    assert observed["outcome"] == "VERIFIED"

    rows = database.engine.connect()
    records = rows.execute(
        "SELECT requester_id,outcome,observed_lifecycle_event_id,policy_version_id,"
        "proof_checked_at,expires_at,created_at FROM registry.verification_records "
        "ORDER BY created_at"
    ).fetchall()
    rows.close()
    assert sorted(row[0] for row in records) == sorted([applicant, officer])
    assert all(row[1] == "VERIFIED" and row[2] for row in records)
    assert all(row[4] is None for row in records)
    assert all(row[5] > row[6] for row in records)

    # Unissued preparation rows never disclose status.
    pending = execute(
        database, caller(applicant), "SELECT citizen.verify(:reference,:correlation)",
        reference=pending_reference, correlation=uuid4(),
    )
    assert pending["outcome"] == "NOT_DISCLOSED"
    assert pending["certificateNumber"] is None and pending["issuedAt"] is None
    assert pending["lifecycleState"] is None and pending["preparationState"] is None


def test_adverse_lifecycle_outcome_after_revocation(database, data, admin):
    case = own_case(admin, database, data)
    reference = uuid4()
    seeded = seed_certificate(
        admin, data, case, reference=reference, number="SYNTHETIC-CERT-0002", issued=True
    )
    revoked = uuid4()
    insert(
        admin,
        "registry.certificate_lifecycle_events",
        id=revoked,
        certificate_id=seeded["certificate"],
        sequence=2,
        predecessor_id=seeded["lifecycle"],
        kind="CertificateRevoked",
        resulting_state="REVOKED",
        decision_id=seeded["approval"],
        manifest_id=data["manifest"],
        effective_at=datetime.now(UTC),
    )
    admin.execute(
        "UPDATE registry.certificates SET current_lifecycle_event_id=%s WHERE id=%s",
        (revoked, seeded["certificate"]),
    )
    admin.commit()
    adverse = execute(
        database, caller(data["actors"][5]), "SELECT citizen.verify(:reference,:correlation)",
        reference=reference, correlation=uuid4(),
    )
    assert adverse["outcome"] == "ADVERSE" and adverse["lifecycleState"] == "REVOKED"
    assert adverse["certificateNumber"] == "SYNTHETIC-CERT-0002"
    rows = database.engine.connect()
    assert rows.execute(
        "SELECT count(*) FROM registry.verification_records WHERE outcome='ADVERSE'"
    ).scalar_one() == 1
    rows.close()


def test_citizen_http_bounds_allowlists_and_identity(runtime_settings, database, data, seeded):
    class SyntheticVerifier:
        def verify(self, token):
            mapping = {
                "5": data["actors"][5],
                "1": data["actors"][1],
                "svc": seeded["user"],
            }
            return caller(mapping[token])

        def close(self):
            pass

    from fastapi.testclient import TestClient

    from app.main import create_app

    with TestClient(create_app(runtime_settings, verifier=SyntheticVerifier())) as client:
        assert client.get("/api/v1/citizen/applications").status_code == 401
        client.headers["Authorization"] = "Bearer 5"
        for path in ("applications", "properties", "certificates", "notifications"):
            response = client.get(f"/api/v1/citizen/{path}")
            assert response.status_code == 200, response.text
            body = response.json()
            assert body["success"] is True and body["data"]["items"] == []
        assert client.get("/api/v1/citizen/properties?limit=0").status_code == 422
        assert client.get("/api/v1/citizen/properties?limit=51").status_code == 422
        assert client.get("/api/v1/citizen/notifications?cursor=bad").status_code == 422
        assert client.get("/api/v1/citizen/notifications?cursor=" + "x" * 64).status_code == 422

        reference = str(uuid4())
        verified = client.get(f"/api/v1/citizen/verify/{reference}")
        assert verified.status_code == 200
        assert verified.json()["data"]["outcome"] == "NOT_FOUND"
        assert client.get("/api/v1/citizen/verify/not-a-uuid").status_code == 422

        client.headers["Authorization"] = "Bearer svc"
        denied = client.get("/api/v1/citizen/applications")
        assert denied.status_code == 403
        assert denied.json()["error"]["code"] == "CITIZEN_ACCESS_DENIED"

        # The citizen module is read/verify only; no unreviewed write routes exist.
        client.headers["Authorization"] = "Bearer 5"
        assert client.post("/api/v1/citizen/applications", json={}).status_code == 405
        assert client.delete("/api/v1/citizen/properties").status_code == 405


