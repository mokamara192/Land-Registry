"""Reviewed identity administration; no land-record mutation entry point."""
import json
from uuid import NAMESPACE_URL, uuid5

from alembic import op

from migrations.support import ASSETS, asset, execute, refuse_downgrade

revision = "0005_identity_access"
down_revision = "0004_foundation_boundary"


def upgrade():
    asset("identity-tables.sql")
    model=json.loads((ASSETS/"identity-role-templates.json").read_text(encoding="utf-8"))
    tables=("iam.roles","iam.permissions","iam.role_permissions","foundation.collection_seals")
    for table in tables:
        execute(f"CREATE POLICY identity_template_deployment ON {table} TO dlrbvp_owner USING(true) WITH CHECK(true);")
    connection=op.get_bind().connection.driver_connection
    for role in model["roles"]:
        connection.execute("INSERT INTO iam.roles(id,code,revision,label) VALUES(%s,%s,1,%s)",
                           (role["id"],role["code"],role["label"]))
        for permission in role["permissions"]:
            permission_id=uuid5(NAMESPACE_URL,"https://dlrbvp.invalid/permissions/"+permission)
            connection.execute("INSERT INTO iam.permissions(id,code,description) VALUES(%s,%s,%s) ON CONFLICT(code) DO NOTHING",
                               (permission_id,permission,"Engineering capability; current scope and feature gates apply"))
            connection.execute("INSERT INTO iam.role_permissions(role_id,permission_id) "
                               "SELECT %s,id FROM iam.permissions WHERE code=%s",(role["id"],permission))
        connection.execute("SELECT foundation.seal_collection('role_permissions',%s)",(role["id"],))
    for table in tables:
        execute(f"DROP POLICY identity_template_deployment ON {table};")
    asset("identity-access.sql")


def downgrade():
    refuse_downgrade()
