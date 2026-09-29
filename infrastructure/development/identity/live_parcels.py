"""Phase 7 acceptance using real Keycloak identities and reviewed registry grants."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import psycopg
from validation import require


def exercise(call, change, fixture, db, name):
    """Called after independent reviewers provision the authenticated test officer."""
    with psycopg.connect(**db.connection_options(name)) as connection:
        role = connection.execute(
            "SELECT id FROM iam.roles WHERE code='SURVEYOR' AND revision=2"
        ).fetchone()[0]

    def assign(role_id, version):
        change(
            "GRANT_ROLE",
            dict(
                roleId=str(role_id),
                scope="JURISDICTION",
                jurisdictionId=str(fixture["jurisdiction"]),
                validUntil=(datetime.now(UTC) + timedelta(hours=1)).isoformat(),
                mandateManifestId=str(fixture["manifest"]),
                expectedVersion=version,
            ),
        )

    search = {"jurisdictionId": str(fixture["jurisdiction"])}
    assign(fixture["role"], "1")
    call(2, "GET", "/api/v1/parcels", 403, params=search)
    assign(role, "2")
    require(
        call(2, "GET", "/api/v1/parcels", params=search)["data"]["items"] == [],
        "new role revision grants preparation scope",
    )
    shape = dict(
        type="Polygon",
        coordinates=[[[-13, 8], [-12.999, 8], [-12.999, 8.001], [-13, 8.001], [-13, 8]]],
    )
    body = dict(
        parcelId=str(uuid4()),
        operationId=str(uuid4()),
        expectedVersion="0",
        policyVersionId=str(fixture["policy"]),
        manifestId=str(fixture["manifest"]),
        jurisdictionId=str(fixture["jurisdiction"]),
        geometry=shape,
    )
    route = "/api/v1/parcels/" + body["parcelId"]
    created = call(2, "POST", "/api/v1/parcels", 201, json=body)["data"]
    require(
        created["recordState"] == "PROVISIONAL" and created["boundaryVersionId"] is None,
        "creation conveys no accepted boundary",
    )
    require(
        call(2, "POST", "/api/v1/parcels", 201, json=body)["data"] == created,
        "retained operation receipt",
    )
    require(call(2, "GET", route)["data"]["geometry"] == shape, "coordinate preservation")
    updated = {k: v for k, v in body.items() if k != "parcelId"}
    updated.update(operationId=str(uuid4()), expectedVersion="1")
    require(call(2, "PUT", route, json=updated)["data"]["version"] == "2", "new draft revision")
    call(2, "PUT", route, 409, json=updated | {"operationId": str(uuid4())})
    call(
        2,
        "POST",
        "/api/v1/parcels",
        403,
        json=body
        | {"operationId": str(uuid4()), "parcelId": str(uuid4()), "jurisdictionId": str(uuid4())},
    )
    checked = call(2, "POST", "/api/v1/gis/geometry/analyze", json=search | {"geometry": shape})
    preview = checked["data"]
    require(
        preview["valid"] and not preview["authoritative"] and preview["previewComplete"],
        "bounded preliminary analysis",
    )
    require(preview["matches"][0]["relation"] == "EQUAL", "duplicate geometry detected")
    mapped = call(
        2,
        "GET",
        "/api/v1/maps/parcels",
        params=search | dict(west=-13.1, south=7.9, east=-12.9, north=8.1),
    )["data"]
    require(
        mapped["features"][0]["geometry"] == shape and mapped["displayOnly"],
        "scoped display geometry",
    )
    retire = {k: body[k] for k in ("policyVersionId", "manifestId")}
    retire.update(operationId=str(uuid4()), expectedVersion="2")
    require(
        call(2, "DELETE", route, json=retire)["data"]["recordState"] == "RETIRED",
        "retirement preserves record",
    )
    require(len(call(2, "GET", route + "/history")["data"]["items"]) == 3, "history retained")
    require(
        call(2, "GET", route + "/versions/1")["data"]["geometry"] == shape,
        "original coordinates retained",
    )
    grants = call(2, "GET", "/api/v1/auth/grants")["data"]["grants"]
    read_grant, write_grant = [
        next(g["grantId"] for g in grants if g["permission"] == code)
        for code in ("parcel.read", "parcel.draft.manage")
    ]
    change("REVOKE_GRANT", dict(grantId=str(read_grant), expectedVersion="3"))
    call(2, "GET", route, 403)
    call(2, "GET", "/api/v1/parcels", 403, params=search)
    change("REVOKE_GRANT", dict(grantId=str(write_grant), expectedVersion="4"))
    call(2, "POST", "/api/v1/parcels", 403, json=body)
    call(2, "GET", "/api/v1/auth/me")
