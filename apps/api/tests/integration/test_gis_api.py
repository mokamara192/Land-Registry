"""PR1-M3 GIS and cadastral endpoints against the live API, with real Keycloak tokens.

Writes go to the development database. Every created parcel is a uniquely
placed synthetic test parcel (data_origin PROTOTYPE_API) in a reserved test
strip, chosen only after the server confirms the location is CLEAR, so repeated
runs never collide with each other or with the seed.
"""

from __future__ import annotations

import random
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest

API_BASE = "http://localhost:8000"

#: Reserved strip for API test parcels: inside Western Area Urban's synthetic
#: boundary and the UTM 28N zone, away from the seed fixtures.
TEST_STRIP_LON = (-13.290, -13.250)
TEST_STRIP_LAT = (8.390, 8.440)
SIDE = 0.0002


@pytest.fixture(scope="module")
def client() -> httpx.Client:
    try:
        httpx.get(f"{API_BASE}/health", timeout=5.0).raise_for_status()
    except httpx.HTTPError as exc:
        pytest.skip(f"API unreachable at {API_BASE}: {type(exc).__name__}")
    return httpx.Client(base_url=API_BASE, timeout=30.0)


def square(lon: float, lat: float, size: float = SIDE) -> dict[str, Any]:
    ring = [[lon, lat], [lon + size, lat], [lon + size, lat + size], [lon, lat + size], [lon, lat]]
    return {"type": "Polygon", "coordinates": [[[round(x, 7), round(y, 7)] for x, y in ring]]}


def clear_square(client: httpx.Client, header: dict[str, str]) -> dict[str, Any]:
    """A test square the server confirms is CLEAR of every active parcel."""
    rng = random.SystemRandom()
    for _ in range(20):
        candidate = square(rng.uniform(*TEST_STRIP_LON), rng.uniform(*TEST_STRIP_LAT))
        body = client.post(
            "/api/v1/gis/validate", json={"geometry": candidate}, headers=header
        ).json()
        if body["geometryValid"] and body["spatialStatus"] == "CLEAR":
            return candidate
    raise AssertionError("could not find a clear test location")


@pytest.fixture(scope="module")
def created_parcel(client: httpx.Client, token_factory) -> dict[str, Any]:  # type: ignore[no-untyped-def]
    header = {"Authorization": f"Bearer {token_factory('land_officer')}"}
    geometry = clear_square(client, header)
    response = client.post(
        "/api/v1/parcels",
        json={"districtCode": "WAU", "geometry": geometry, "landUse": "RESIDENTIAL"},
        headers=header,
    )
    assert response.status_code == 201, response.text
    return {"body": response.json(), "geometry": geometry}


VALID_PROBE = square(-13.2700, 8.4000)
M3_ENDPOINTS = [
    ("GET", "/api/v1/districts", None),
    ("POST", "/api/v1/gis/validate", {"geometry": VALID_PROBE}),
    ("POST", "/api/v1/parcels", {"districtCode": "WAU", "geometry": VALID_PROBE}),
    ("GET", "/api/v1/parcels/00000000-0000-0000-0000-000000000000", None),
    ("GET", "/api/v1/parcels/00000000-0000-0000-0000-000000000000/adjacent-parcels", None),
    (
        "POST",
        "/api/v1/surveys",
        {
            "parcelId": "00000000-0000-0000-0000-000000000000",
            "surveyPurpose": "RESURVEY",
            "assignedSurveyorSubject": "x",
            "captureMethod": "GNSS_HANDHELD",
        },
    ),
    ("GET", "/api/v1/surveys/00000000-0000-0000-0000-000000000000", None),
    (
        "POST",
        "/api/v1/surveys/00000000-0000-0000-0000-000000000000/points",
        {
            "expectedVersion": 1,
            "points": [
                {
                    "sequence": 1,
                    "latitude": 8.4,
                    "longitude": -13.27,
                    "capturedAt": "2026-10-21T09:00:00Z",
                }
            ],
        },
    ),
    ("GET", "/api/v1/surveys/00000000-0000-0000-0000-000000000000/validation", None),
]


def _call(
    client: httpx.Client, method: str, path: str, body: Any, headers: dict[str, str] | None = None
) -> httpx.Response:
    return client.request(method, path, json=body, headers=headers or {})


# =============================================================================
# Authentication and authorisation
# =============================================================================
class TestAuthentication:
    @pytest.mark.parametrize(("method", "path", "body"), M3_ENDPOINTS)
    def test_every_m3_endpoint_requires_a_token(
        self, client: httpx.Client, method: str, path: str, body: Any
    ) -> None:
        response = _call(client, method, path, body)
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "unauthenticated"

    @pytest.mark.parametrize(("method", "path", "body"), M3_ENDPOINTS)
    def test_invalid_token_is_401(
        self, client: httpx.Client, method: str, path: str, body: Any
    ) -> None:
        response = _call(client, method, path, body, {"Authorization": "Bearer not.a.token"})
        assert response.status_code == 401


class TestAuthorization:
    @pytest.mark.parametrize("role", ["citizen", "no_roles"])
    @pytest.mark.parametrize(("method", "path", "body"), M3_ENDPOINTS)
    def test_citizens_and_roleless_users_get_no_cadastral_access(
        self,
        client: httpx.Client,
        auth_header,
        role: str,
        method: str,
        path: str,
        body: Any,  # type: ignore[no-untyped-def]
    ) -> None:
        response = _call(client, method, path, body, auth_header(role))
        assert response.status_code == 403, response.text
        assert response.json()["error"]["code"] == "forbidden"
        assert "requiredCapabilities" in response.json()["error"]["details"]

    @pytest.mark.parametrize("role", ["surveyor", "district_admin", "national_admin"])
    def test_only_parcel_registrars_create_parcels(
        self, client: httpx.Client, auth_header, role: str
    ) -> None:  # type: ignore[no-untyped-def]
        response = client.post(
            "/api/v1/parcels",
            json={"districtCode": "WAU", "geometry": VALID_PROBE},
            headers=auth_header(role),
        )
        assert response.status_code == 403

    @pytest.mark.parametrize("role", ["surveyor", "national_admin"])
    def test_only_assigners_create_surveys(
        self, client: httpx.Client, auth_header, role: str
    ) -> None:  # type: ignore[no-untyped-def]
        method, path, body = M3_ENDPOINTS[5]
        assert _call(client, method, path, body, auth_header(role)).status_code == 403

    @pytest.mark.parametrize("role", ["land_officer", "district_admin", "national_admin"])
    def test_non_surveyors_cannot_capture_points(
        self, client: httpx.Client, auth_header, role: str
    ) -> None:  # type: ignore[no-untyped-def]
        method, path, body = M3_ENDPOINTS[7]
        assert _call(client, method, path, body, auth_header(role)).status_code == 403

    @pytest.mark.parametrize("role", ["surveyor", "land_officer"])
    def test_field_and_review_roles_may_validate_geometry(
        self, client: httpx.Client, auth_header, role: str
    ) -> None:  # type: ignore[no-untyped-def]
        response = client.post(
            "/api/v1/gis/validate", json={"geometry": VALID_PROBE}, headers=auth_header(role)
        )
        assert response.status_code == 200

    @pytest.mark.parametrize("role", ["land_officer", "district_admin", "national_admin"])
    def test_review_and_admin_roles_may_read_parcels(
        self,
        client: httpx.Client,
        auth_header,
        created_parcel: dict[str, Any],
        role: str,  # type: ignore[no-untyped-def]
    ) -> None:
        parcel_id = created_parcel["body"]["parcel"]["id"]
        assert (
            client.get(f"/api/v1/parcels/{parcel_id}", headers=auth_header(role)).status_code == 200
        )

    def test_surveyors_cannot_read_the_register(
        self,
        client: httpx.Client,
        auth_header,
        created_parcel: dict[str, Any],  # type: ignore[no-untyped-def]
    ) -> None:
        parcel_id = created_parcel["body"]["parcel"]["id"]
        assert (
            client.get(f"/api/v1/parcels/{parcel_id}", headers=auth_header("surveyor")).status_code
            == 403
        )


class TestRoleBypassAttempts:
    def test_role_headers_are_ignored(self, client: httpx.Client, auth_header) -> None:  # type: ignore[no-untyped-def]
        headers = {
            **auth_header("citizen"),
            "X-Roles": "land_officer",
            "X-User-Role": "national_admin",
            "X-Capabilities": "parcel:register",
        }
        response = client.post(
            "/api/v1/parcels",
            json={"districtCode": "WAU", "geometry": VALID_PROBE},
            headers=headers,
        )
        assert response.status_code == 403

    def test_role_query_parameters_are_ignored(self, client: httpx.Client, auth_header) -> None:  # type: ignore[no-untyped-def]
        response = client.get(
            "/api/v1/districts?role=land_officer&capability=parcel:register",
            headers=auth_header("citizen"),
        )
        assert response.status_code == 403

    def test_claims_in_the_body_are_rejected(self, client: httpx.Client, auth_header) -> None:  # type: ignore[no-untyped-def]
        """Unknown body fields are refused outright; they never reach authorisation or the database."""
        response = client.post(
            "/api/v1/gis/validate",
            json={
                "geometry": VALID_PROBE,
                "roles": ["national_admin"],
                "capabilities": ["parcel:register"],
            },
            headers=auth_header("surveyor"),
        )
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "validation_error"

    def test_client_supplied_measurements_and_status_are_rejected(
        self, client: httpx.Client, auth_header
    ) -> None:  # type: ignore[no-untyped-def]
        response = client.post(
            "/api/v1/parcels",
            json={
                "districtCode": "WAU",
                "geometry": VALID_PROBE,
                "areaSqm": 1,
                "perimeterM": 1,
                "status": "REGISTERED",
                "createdBySubject": "someone-else",
            },
            headers=auth_header("land_officer"),
        )
        assert response.status_code == 422
        rejected = {e["field"] for e in response.json()["error"]["details"]["errors"]}
        assert {
            "body.areaSqm",
            "body.perimeterM",
            "body.status",
            "body.createdBySubject",
        } <= rejected


# =============================================================================
# Behaviour
# =============================================================================
class TestReferenceGeography:
    def test_both_pr1_districts_are_listed_as_synthetic(
        self, client: httpx.Client, auth_header
    ) -> None:  # type: ignore[no-untyped-def]
        districts = {
            d["code"]: d
            for d in client.get("/api/v1/districts", headers=auth_header("land_officer")).json()
        }
        assert districts["WAU"]["name"] == "Western Area Urban"
        assert districts["WAR"]["name"] == "Western Area Rural"
        assert {d["boundarySource"] for d in districts.values()} == {"SYNTHETIC"}
        assert all(c["synthetic"] for d in districts.values() for c in d["communities"])


class TestParcels:
    def test_created_parcel_is_provisional_and_server_measured(
        self, created_parcel: dict[str, Any]
    ) -> None:
        parcel = created_parcel["body"]["parcel"]
        assert parcel["status"] == "PROVISIONAL"
        assert parcel["parcelRef"].startswith("SL-WAU-")
        assert (parcel["storageSrid"], parcel["measurementSrid"]) == (4326, 32628)
        # 0.0002 deg square near 8.4 N: about 22 m x 22 m.
        assert 450 < parcel["areaSqm"] < 520
        assert 85 < parcel["perimeterM"] < 92
        assert parcel["dataOrigin"] == "PROTOTYPE_API"
        assert created_parcel["body"]["validation"]["geometryValid"] is True

    def test_parcel_record_exposes_no_owner_or_personal_data(
        self,
        client: httpx.Client,
        auth_header,
        created_parcel: dict[str, Any],  # type: ignore[no-untyped-def]
    ) -> None:
        parcel_id = created_parcel["body"]["parcel"]["id"]
        raw = client.get(
            f"/api/v1/parcels/{parcel_id}", headers=auth_header("land_officer")
        ).text.lower()
        for forbidden in (
            "owner",
            "person",
            "displayname",
            "document",
            "createdbysubject",
            "audit",
        ):
            assert forbidden not in raw

    def test_duplicate_geometry_is_refused_with_409(
        self,
        client: httpx.Client,
        auth_header,
        created_parcel: dict[str, Any],  # type: ignore[no-untyped-def]
    ) -> None:
        response = client.post(
            "/api/v1/parcels",
            json={"districtCode": "WAU", "geometry": created_parcel["geometry"]},
            headers=auth_header("land_officer"),
        )
        assert response.status_code == 409
        error = response.json()["error"]
        assert error["code"] == "spatial_conflict"
        assert error["details"]["spatialStatus"] == "DUPLICATE"

    def test_touching_neighbour_is_reported_by_adjacency(
        self,
        client: httpx.Client,
        auth_header,
        created_parcel: dict[str, Any],  # type: ignore[no-untyped-def]
    ) -> None:
        header = auth_header("land_officer")
        lon, lat = created_parcel["geometry"]["coordinates"][0][0]
        east = square(lon + SIDE, lat)
        check = client.post("/api/v1/gis/validate", json={"geometry": east}, headers=header).json()
        if check["spatialStatus"] != "TOUCHING" or len(check["relationships"]) != 1:
            pytest.skip("east neighbour location is occupied by an earlier run")
        created = client.post(
            "/api/v1/parcels", json={"districtCode": "WAU", "geometry": east}, headers=header
        )
        assert created.status_code == 201, created.text
        parcel_id = created_parcel["body"]["parcel"]["id"]
        adjacency = client.get(
            f"/api/v1/parcels/{parcel_id}/adjacent-parcels", headers=header
        ).json()
        refs = {a["parcelRef"]: a for a in adjacency["adjacent"]}
        neighbour = refs[created.json()["parcel"]["parcelRef"]]
        assert neighbour["touchType"] == "EDGE"
        assert 20 < neighbour["sharedBoundaryM"] < 24
        assert "not establish a legally recognised" in adjacency["notice"]

    def test_self_intersecting_boundary_is_422(self, client: httpx.Client, auth_header) -> None:  # type: ignore[no-untyped-def]
        bowtie = {
            "type": "Polygon",
            "coordinates": [
                [[-13.27, 8.40], [-13.269, 8.401], [-13.269, 8.40], [-13.27, 8.401], [-13.27, 8.40]]
            ],
        }
        response = client.post(
            "/api/v1/parcels",
            json={"districtCode": "WAU", "geometry": bowtie},
            headers=auth_header("land_officer"),
        )
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "geometry_self_intersecting"

    def test_out_of_zone_boundary_is_422(self, client: httpx.Client, auth_header) -> None:  # type: ignore[no-untyped-def]
        response = client.post(
            "/api/v1/parcels",
            json={"districtCode": "WAU", "geometry": square(-11.0, 8.4)},
            headers=auth_header("land_officer"),
        )
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "geometry_outside_measurement_zone"

    def test_unknown_district_is_422(self, client: httpx.Client, auth_header) -> None:  # type: ignore[no-untyped-def]
        response = client.post(
            "/api/v1/parcels",
            json={"districtCode": "ZZZ", "geometry": VALID_PROBE},
            headers=auth_header("land_officer"),
        )
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "reference_not_found"

    def test_unknown_parcel_is_404(self, client: httpx.Client, auth_header) -> None:  # type: ignore[no-untyped-def]
        response = client.get(
            "/api/v1/parcels/00000000-0000-0000-0000-000000000000",
            headers=auth_header("land_officer"),
        )
        assert response.status_code == 404

    def test_validation_reports_failing_step_without_writing(
        self, client: httpx.Client, auth_header
    ) -> None:  # type: ignore[no-untyped-def]
        open_ring = {
            "type": "Polygon",
            "coordinates": [[[-13.27, 8.40], [-13.26, 8.40], [-13.26, 8.41], [-13.27, 8.41]]],
        }
        body = client.post(
            "/api/v1/gis/validate", json={"geometry": open_ring}, headers=auth_header("surveyor")
        ).json()
        assert body["geometryValid"] is False
        assert body["failure"]["code"] == "geometry_ring_not_closed"
        assert body["measurement"] is None


class TestSurveys:
    def test_assign_capture_and_validate_a_survey(
        self,
        client: httpx.Client,
        auth_header,
        created_parcel: dict[str, Any],  # type: ignore[no-untyped-def]
    ) -> None:
        surveyor_subject = client.get("/api/v1/me", headers=auth_header("surveyor")).json()[
            "subject"
        ]
        parcel_id = created_parcel["body"]["parcel"]["id"]

        assigned = client.post(
            "/api/v1/surveys",
            json={
                "parcelId": parcel_id,
                "surveyPurpose": "VERIFICATION",
                "assignedSurveyorSubject": surveyor_subject,
                "captureMethod": "GNSS_HANDHELD",
                "horizontalAccuracyTargetM": 5,
            },
            headers=auth_header("land_officer"),
        )
        assert assigned.status_code == 201, assigned.text
        survey = assigned.json()
        assert (survey["status"], survey["pointCount"], survey["version"]) == ("ASSIGNED", 0, 1)

        ring = created_parcel["body"]["parcel"]["geometry"]["coordinates"][0][0][:-1]
        now = datetime.now(UTC).isoformat()
        points = [
            {
                "sequence": i,
                "latitude": lat,
                "longitude": lon,
                "horizontalAccuracyM": 3.2,
                "capturedAt": now,
                **({"altitudeM": 41.5} if i == 1 else {}),
            }
            for i, (lon, lat) in enumerate(ring, start=1)
        ]
        captured = client.post(
            f"/api/v1/surveys/{survey['id']}/points",
            json={"expectedVersion": 1, "points": points},
            headers=auth_header("surveyor"),
        )
        assert captured.status_code == 200, captured.text
        body = captured.json()
        assert body["status"] == "IN_PROGRESS"
        assert body["pointCount"] == 4
        assert body["points"][0]["altitudeM"] == 41.5
        assert body["points"][1]["altitudeM"] is None  # altitude is optional
        assert body["points"][0]["horizontalAccuracyM"] == 3.2
        assert body["draftGeometry"]["type"] == "Polygon"

        again = client.post(
            f"/api/v1/surveys/{survey['id']}/points",
            json={"expectedVersion": 2, "points": points[:1]},
            headers=auth_header("surveyor"),
        )
        assert again.status_code == 409
        assert again.json()["error"]["code"] == "duplicate_point_sequence"

        # The verification survey re-traces the parcel itself, which is excluded.
        report = client.get(
            f"/api/v1/surveys/{survey['id']}/validation", headers=auth_header("land_officer")
        ).json()
        assert report["geometryValid"] is True
        assert report["spatialStatus"] in ("CLEAR", "TOUCHING")

        # The register is untouched by survey capture.
        parcel = client.get(
            f"/api/v1/parcels/{parcel_id}", headers=auth_header("land_officer")
        ).json()
        assert (
            parcel["geometry"]["coordinates"]
            == created_parcel["body"]["parcel"]["geometry"]["coordinates"]
        )

        assert (
            client.get(
                f"/api/v1/surveys/{survey['id']}", headers=auth_header("surveyor")
            ).status_code
            == 200
        )

    def test_surveyors_only_capture_their_own_assignments(
        self,
        client: httpx.Client,
        auth_header,
        created_parcel: dict[str, Any],  # type: ignore[no-untyped-def]
    ) -> None:
        # PR2-M1: the assignee must be an eligible surveyor (an active surveyor
        # membership covering the parcel), so the "other" surveyor is surveyor.wau,
        # not an arbitrary subject.
        other = client.get("/api/v1/me", headers=auth_header("surveyor_wau")).json()["subject"]
        assigned = client.post(
            "/api/v1/surveys",
            json={
                "parcelId": created_parcel["body"]["parcel"]["id"],
                "surveyPurpose": "VERIFICATION",
                "assignedSurveyorSubject": other,
                "captureMethod": "GNSS_HANDHELD",
            },
            headers=auth_header("land_officer"),
        )
        assert assigned.status_code == 201, assigned.text
        survey_id = assigned.json()["id"]
        _, path, body = M3_ENDPOINTS[7]
        refused = client.post(
            path.replace("00000000-0000-0000-0000-000000000000", survey_id),
            json=body,
            headers=auth_header("surveyor"),
        )
        assert refused.status_code == 403
        assert (
            client.get(f"/api/v1/surveys/{survey_id}", headers=auth_header("surveyor")).status_code
            == 403
        )
