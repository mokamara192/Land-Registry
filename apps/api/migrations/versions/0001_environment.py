"""Extension preflight and separate domain namespaces."""

from migrations.support import catalogue, execute, refuse_downgrade

revision = "0001_environment"
down_revision = None


def upgrade() -> None:
    execute("""
    DO $$ BEGIN
      IF current_setting('server_version_num')::integer < 180000
         OR current_setting('server_version_num')::integer >= 190000
         OR public.postgis_lib_version() NOT LIKE '3.6.%' THEN
        RAISE EXCEPTION 'Unreviewed PostgreSQL/PostGIS version pair';
      END IF;
      IF current_user <> 'dlrbvp_owner' THEN RAISE EXCEPTION 'Wrong migration owner'; END IF;
    END $$;
    ALTER DEFAULT PRIVILEGES FOR ROLE dlrbvp_owner REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
    REVOKE CREATE ON SCHEMA public FROM PUBLIC;
    """)
    for schema in catalogue()["schemas"]:
        execute(
            f"CREATE SCHEMA {schema} AUTHORIZATION dlrbvp_owner; "
            f"REVOKE ALL ON SCHEMA {schema} FROM PUBLIC;"
        )


def downgrade() -> None:
    refuse_downgrade()
