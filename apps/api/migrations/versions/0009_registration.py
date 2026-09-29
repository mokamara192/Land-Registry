"""Development-gated registration lifecycle; preserve all earlier applied revisions."""

import json
from uuid import NAMESPACE_URL, uuid5

from alembic import op

from migrations.support import ASSETS, asset, execute, refuse_downgrade

revision = "0009_registration"
down_revision = "0008_parcel_spatial_resolution"


def upgrade():
    asset("registration-tables.sql")
    for table in (
        "iam.roles",
        "iam.permissions",
        "iam.role_permissions",
        "foundation.collection_seals",
    ):
        execute(
            f"CREATE POLICY registration_deploy ON {table} TO dlrbvp_owner "
            "USING(true) WITH CHECK(true)"
        )
    connection = op.get_bind().connection.driver_connection
    for role in json.loads((ASSETS / "registration-role-templates.json").read_text())["roles"]:
        connection.execute(
            "INSERT INTO iam.roles(id,code,revision,label) VALUES(%s,%s,3,%s)",
            (role["id"], role["code"], role["label"]),
        )
        for permission in role["permissions"]:
            permission_id = uuid5(NAMESPACE_URL, "https://dlrbvp.invalid/permissions/" + permission)
            connection.execute(
                "INSERT INTO iam.permissions(id,code,description) VALUES(%s,%s,%s) "
                "ON CONFLICT(code) DO NOTHING",
                (
                    permission_id,
                    permission,
                    "Development-gated registration capability; institutional acceptance required",
                ),
            )
            connection.execute(
                "INSERT INTO iam.role_permissions(role_id,permission_id) "
                "SELECT %s,id FROM iam.permissions WHERE code=%s",
                (role["id"], permission),
            )
        connection.execute(
            "SELECT foundation.seal_collection('role_permissions',%s)", (role["id"],)
        )
    for table in (
        "iam.roles",
        "iam.permissions",
        "iam.role_permissions",
        "foundation.collection_seals",
    ):
        execute(f"DROP POLICY registration_deploy ON {table}")
    asset("registration-parcel-link.sql")
    asset("registration-security.sql")
    asset("registration-guards.sql")
    asset("registration-survey.sql")
    asset("registration-record.sql")
    asset("registration-commands.sql")
    asset("registration-reads.sql")


def downgrade():
    refuse_downgrade()
