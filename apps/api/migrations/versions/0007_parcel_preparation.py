"""Provisional parcel preparation and scoped GIS; accepted boundaries remain closed."""

import json
from uuid import NAMESPACE_URL, uuid5

from alembic import op

from migrations.support import ASSETS, asset, execute, refuse_downgrade

revision = "0007_parcel_preparation"
down_revision = "0006_identity_review"


def upgrade():
    asset("parcel-tables.sql")
    tables = ("iam.roles", "iam.permissions", "iam.role_permissions", "foundation.collection_seals")
    for table in tables:
        execute(
            f"CREATE POLICY parcel_template_deployment ON {table} TO dlrbvp_owner "
            "USING(true) WITH CHECK(true)"
        )
    connection = op.get_bind().connection.driver_connection
    for role in json.loads((ASSETS / "parcel-role-templates.json").read_text())["roles"]:
        connection.execute(
            "INSERT INTO iam.roles(id,code,revision,label) VALUES(%s,%s,2,%s)",
            (role["id"], role["code"], role["label"]),
        )
        for permission in role["permissions"]:
            permission_id = uuid5(NAMESPACE_URL, "https://dlrbvp.invalid/permissions/" + permission)
            connection.execute(
                "INSERT INTO iam.permissions(id,code,description) VALUES(%s,%s,%s) "
                "ON CONFLICT(code) DO NOTHING",
                (permission_id, permission, "Scoped engineering capability; feature gates apply"),
            )
            connection.execute(
                "INSERT INTO iam.role_permissions(role_id,permission_id) "
                "SELECT %s,id FROM iam.permissions WHERE code=%s",
                (role["id"], permission),
            )
        connection.execute(
            "SELECT foundation.seal_collection('role_permissions',%s)", (role["id"],)
        )
    for table in tables:
        execute(f"DROP POLICY parcel_template_deployment ON {table}")
    asset("parcel-role-assignment.sql")
    asset("parcel-security.sql")
    asset("parcel-functions.sql")
    asset("parcel-spatial.sql")


def downgrade():
    refuse_downgrade()
