"""Full foreign-key graph, indexes and immutable history protections."""

from migrations.support import catalogue, execute, refuse_downgrade

revision = "0003_integrity"
down_revision = "0002_domain_tables"


def upgrade() -> None:
    model = catalogue()
    for number, foreign in enumerate(model["foreignKeys"], 1):
        execute(
            f"ALTER TABLE {foreign['table']} ADD CONSTRAINT fk_{number:03} "
            f"FOREIGN KEY ({foreign['columns']}) REFERENCES {foreign['target']} "
            f"({foreign['targetColumns']}) {foreign['options']};"
        )
    for index in model["indexes"]:
        unique = "UNIQUE " if index["unique"] else ""
        where = " WHERE " + index["where"] if index["where"] else ""
        execute(
            f"CREATE {unique}INDEX {index['name']} ON {index['table']} "
            f"USING {index['method']} ({index['expression']}){where};"
        )
    execute("""
    CREATE FUNCTION ops.reject_history_mutation() RETURNS trigger
    LANGUAGE plpgsql SET search_path=pg_catalog AS $$ BEGIN
      RAISE EXCEPTION 'Immutable history cannot be modified' USING ERRCODE='23514';
    END $$;
    """)
    for table in model["tables"]:
        if table["mode"] in ("immutable", "versioned-reference"):
            execute(
                f"CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON {table['name']} "
                "FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation(); "
                f"CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON {table['name']} "
                "FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();"
            )
    for schema in model["schemas"]:
        execute(
            f"REVOKE ALL ON ALL TABLES IN SCHEMA {schema} FROM PUBLIC; "
            f"REVOKE ALL ON ALL FUNCTIONS IN SCHEMA {schema} FROM PUBLIC;"
        )


def downgrade() -> None:
    refuse_downgrade()
