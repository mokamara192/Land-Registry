"""Approved roots, snapshots, GIS, evidence, operations and proof tables."""

from migrations.support import catalogue, execute, refuse_downgrade

revision = "0002_domain_tables"
down_revision = "0001_environment"


def upgrade() -> None:
    for table in catalogue()["tables"]:
        definition = ",\n".join(table["columns"] + table["constraints"])
        execute(
            f"CREATE TABLE {table['name']} ({definition}); "
            f"ALTER TABLE {table['name']} ENABLE ROW LEVEL SECURITY; "
            f"ALTER TABLE {table['name']} FORCE ROW LEVEL SECURITY;"
        )


def downgrade() -> None:
    refuse_downgrade()
