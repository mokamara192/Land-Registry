"""Preserving bootstrap for the isolated Phase 5 database; no reset or drop command."""

import argparse
import csv
import hashlib
import json
import os
import secrets
import subprocess
import sys
import time
import uuid
from pathlib import Path

import psycopg
from psycopg import sql
from sqlalchemy import URL

BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[2]
API = ROOT / "apps/api"
RUNTIME = BASE / ".runtime"
COMPOSE = ["docker", "compose", "-f", str(BASE / "compose.yaml")]
LOGINS = ("migrator", "api", "worker", "session", "audit")


def private_file(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as output:
        output.write(content)


def run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess:
    return subprocess.run(args, check=True, **kwargs)


def credentials() -> dict:
    return json.loads((RUNTIME / "credentials.json").read_text(encoding="utf-8"))


def protect_runtime() -> None:
    RUNTIME.mkdir(parents=True, exist_ok=True, mode=0o700)
    if os.name == "nt":
        result = run(["whoami", "/user", "/fo", "csv", "/nh"], capture_output=True, text=True)
        sid = next(csv.reader(result.stdout.strip().splitlines()))[1]
        if not sid.startswith("S-1-"):
            raise ValueError("Unable to identify the local credential custodian")
        run(
            [
                "icacls",
                str(RUNTIME),
                "/inheritance:r",
                "/grant:r",
                f"*{sid}:F",
                "*S-1-5-18:F",
                "/T",
                "/Q",
            ],
            capture_output=True,
        )
        run(
            ["icacls", str(RUNTIME), "/grant:r", f"*{sid}:(OI)(CI)F", "*S-1-5-18:(OI)(CI)F", "/Q"],
            capture_output=True,
        )
    else:
        RUNTIME.chmod(0o700)


def connection_options(database: str = "postgres", role: str = "postgres") -> dict:
    data = credentials()
    return dict(
        host="127.0.0.1",
        port=55432,
        dbname=database,
        user=role,
        password=data["passwords"][role],
        connect_timeout=5,
        sslmode="disable",
    )


def database_url(database: str, role: str) -> str:
    options = connection_options(database, role)
    return URL.create(
        "postgresql+psycopg",
        username=role,
        password=options["password"],
        host=options["host"],
        port=options["port"],
        database=database,
        query={"sslmode": "disable"},
    ).render_as_string(hide_password=False)


def prepare() -> None:
    fingerprint = hashlib.sha256((BASE / "compose.yaml").read_bytes()).hexdigest()
    if (RUNTIME / "credentials.json").exists():
        data = credentials()
        if data["configuration_sha256"] != fingerprint:
            raise ValueError(
                "Database configuration changed; review migration, preserve credentials/volume"
            )
        if (RUNTIME / "postgres_password").read_text() != data["passwords"]["postgres"]:
            raise ValueError("Preserved administrator password file differs")
        if (RUNTIME / "context-key").read_text() != data["context_key"]:
            raise ValueError("Preserved context key differs")
        protect_runtime()
        return
    volumes = run(
        [
            "docker",
            "volume",
            "ls",
            "--filter",
            "label=com.docker.compose.project=sl-dlrbvp-foundation-dev",
            "-q",
        ],
        capture_output=True,
        text=True,
    ).stdout.strip()
    if volumes or (RUNTIME.exists() and any(RUNTIME.iterdir())):
        raise ValueError(
            "Existing database state without matching credentials; recover it, do not reset"
        )
    protect_runtime()
    passwords = {
        role: secrets.token_hex(32) for role in ["postgres", *("dlrbvp_" + role for role in LOGINS)]
    }
    data = dict(
        environment="synthetic-development-only",
        configuration_sha256=fingerprint,
        passwords=passwords,
        context_key=secrets.token_hex(32),
    )
    private_file(RUNTIME / "credentials.json", json.dumps(data, indent=2))
    private_file(RUNTIME / "postgres_password", passwords["postgres"])
    private_file(RUNTIME / "context-key", data["context_key"])


def provision_roles(connection: psycopg.Connection) -> None:
    passwords = credentials()["passwords"]
    for suffix in ("owner", "guard", "identity", "gis", "registration", "field", "citizen", *LOGINS):
        name = "dlrbvp_" + suffix
        existing = connection.execute(
            "SELECT rolcanlogin, rolsuper, rolbypassrls, rolcreaterole, rolcreatedb, rolinherit "
            "FROM pg_roles WHERE rolname=%s",
            (name,),
        ).fetchone()
        login = suffix in LOGINS
        if existing:
            if existing != (login, False, False, False, False, False):
                raise ValueError(
                    f"Unexpected existing privileges for {name}; inspect without resetting"
                )
            continue
        statement = sql.SQL(
            "CREATE ROLE {} {} NOINHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE"
        )
        connection.execute(
            statement.format(sql.Identifier(name), sql.SQL("LOGIN" if login else "NOLOGIN"))
        )
        if login:
            connection.execute(
                sql.SQL("ALTER ROLE {} PASSWORD {}").format(
                    sql.Identifier(name), sql.Literal(passwords[name])
                )
            )
    connection.execute("GRANT dlrbvp_owner TO dlrbvp_migrator")
    connection.execute("GRANT dlrbvp_guard TO dlrbvp_owner")
    connection.execute("GRANT dlrbvp_identity TO dlrbvp_owner")
    connection.execute("GRANT dlrbvp_gis TO dlrbvp_owner")
    connection.execute("GRANT dlrbvp_registration TO dlrbvp_owner")
    connection.execute("GRANT dlrbvp_field TO dlrbvp_owner")
    connection.execute("GRANT dlrbvp_citizen TO dlrbvp_owner")
    for suffix in ("api", "worker", "session", "audit"):
        if connection.execute(
            "SELECT EXISTS(SELECT 1 FROM pg_auth_members WHERE member=%s::regrole)",
            ("dlrbvp_" + suffix,),
        ).fetchone()[0]:
            raise ValueError("Unexpected runtime role membership; inspect without resetting")


def wait_for_server() -> None:
    # The image's temporary initialization server may pass pg_isready on its Unix socket.
    # Require the preserved credentials to work over the published TCP connection as well.
    for attempt in range(15):
        try:
            with psycopg.connect(**connection_options()) as connection:
                connection.execute("SELECT 1")
            return
        except psycopg.OperationalError:
            if attempt == 14:
                raise
            time.sleep(1)


def create_database(name: str) -> None:
    if name != "dlrbvp_foundation_dev" and not name.startswith("dlrbvp_test_"):
        raise ValueError("Only this helper's isolated development/test databases are allowed")
    with psycopg.connect(**connection_options(), autocommit=True) as connection:
        provision_roles(connection)
        existing = connection.execute(
            "SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname=%s", (name,)
        ).fetchone()
        if existing and existing[0] != "dlrbvp_owner":
            raise ValueError("Existing database has an unexpected owner; refusing to adopt it")
        if not existing:
            connection.execute(
                sql.SQL(
                    "CREATE DATABASE {} OWNER dlrbvp_owner TEMPLATE template0 ENCODING 'UTF8'"
                ).format(sql.Identifier(name))
            )
        connection.execute(
            sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(sql.Identifier(name))
        )
        for role in LOGINS:
            connection.execute(
                sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
                    sql.Identifier(name), sql.Identifier("dlrbvp_" + role)
                )
            )
    with psycopg.connect(**connection_options(name), autocommit=True) as connection:
        connection.execute("CREATE EXTENSION IF NOT EXISTS postgis WITH SCHEMA public")
        connection.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto WITH SCHEMA public")
        connection.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
        connection.execute("GRANT USAGE ON SCHEMA public TO dlrbvp_owner, dlrbvp_guard")
        connection.execute("GRANT SELECT, REFERENCES ON public.spatial_ref_sys TO dlrbvp_owner")


def migrate(name: str) -> None:
    environment = dict(os.environ, DLRBVP_MIGRATION_URL=database_url(name, "dlrbvp_migrator"))
    run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=API, env=environment)
    key = bytes.fromhex(credentials()["context_key"])
    with psycopg.connect(**connection_options(name)) as connection:
        existing = connection.execute(
            "SELECT secret FROM foundation.context_keys WHERE key_id='dev-v1'"
        ).fetchone()
        if existing and bytes(existing[0]) != key:
            raise ValueError(
                "Existing database context key differs; use reviewed rotation, not replacement"
            )
        if not existing:
            connection.execute(
                "INSERT INTO foundation.context_keys(key_id, secret, environment_code) "
                "VALUES ('dev-v1', %s, 'development')",
                (key,),
            )
    print(f"Migrations applied to isolated {name}; no legal policy or user grants seeded.")


def write_environment(name: str) -> None:
    path = RUNTIME / "api.env"
    if path.exists():
        return
    values = {
        "DLRBVP_ENVIRONMENT": "development",
        "DLRBVP_DATABASE_URL": database_url(name, "dlrbvp_api"),
        "DLRBVP_CONTEXT_KEY_ID": "dev-v1",
        "DLRBVP_CONTEXT_KEY_FILE": (RUNTIME / "context-key").as_posix(),
        "DLRBVP_OIDC_ISSUER": "http://localhost:8080/realms/sl-dlrbvp-dev",
        "DLRBVP_OIDC_JWKS_URL": "http://localhost:8080/realms/sl-dlrbvp-dev/protocol/openid-connect/certs",
        "DLRBVP_OIDC_AUDIENCE": "sl-dlrbvp-api",
    }
    private_file(
        path, "\n".join(f"{key}={json.dumps(value)}" for key, value in values.items()) + "\n"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command", choices=("up", "migrate", "status", "stop", "test", "verify-preservation")
    )
    parser.add_argument("pytest_args", nargs=argparse.REMAINDER, help="Optional arguments for test")
    args = parser.parse_args()
    action = args.command
    if args.pytest_args and action != "test":
        parser.error("Extra arguments are supported only for test")
    if action == "stop":
        run(COMPOSE + ["stop"])
        print("Stopped; database volume and all credentials retained.")
        return
    if action == "status":
        run(COMPOSE + ["ps", "--all"])
        with psycopg.connect(**connection_options("dlrbvp_foundation_dev")) as connection:
            print(connection.execute("SELECT version(), public.postgis_full_version()").fetchone())
        return
    prepare()
    if action == "verify-preservation":
        before = {path.name: path.read_bytes() for path in RUNTIME.iterdir() if path.is_file()}
        with psycopg.connect(**connection_options("dlrbvp_foundation_dev")) as connection:
            database_oid = connection.execute(
                "SELECT oid FROM pg_database WHERE datname=current_database()"
            ).fetchone()
            context = connection.execute(
                "SELECT key_id,secret,active FROM foundation.context_keys ORDER BY key_id"
            ).fetchall()
        run(COMPOSE + ["stop"])
        run(COMPOSE + ["up", "-d", "--wait", "--wait-timeout", "120"])
        wait_for_server()
        migrate("dlrbvp_foundation_dev")
        after = {path.name: path.read_bytes() for path in RUNTIME.iterdir() if path.is_file()}
        with psycopg.connect(**connection_options("dlrbvp_foundation_dev")) as connection:
            if (
                connection.execute(
                    "SELECT oid FROM pg_database WHERE datname=current_database()"
                ).fetchone()
                != database_oid
                or connection.execute(
                    "SELECT key_id,secret,active FROM foundation.context_keys ORDER BY key_id"
                ).fetchall()
                != context
                or before != after
            ):
                raise ValueError("Preservation check failed; retain state for investigation")
        print(
            "Stop/resume and repeated upgrade preserved database identity, "
            "keys and credential files."
        )
    elif action == "up":
        run(COMPOSE + ["up", "-d", "--wait", "--wait-timeout", "120"])
        wait_for_server()
        create_database("dlrbvp_foundation_dev")
        print("Isolated database ready. Run migrate separately after reviewing revisions.")
    elif action == "migrate":
        migrate("dlrbvp_foundation_dev")
        write_environment("dlrbvp_foundation_dev")
    elif action == "test":
        name = "dlrbvp_test_" + uuid.uuid4().hex[:16]
        create_database(name)
        migrate(name)
        private_file(
            RUNTIME / (name + ".json"), json.dumps({"database": name, "created_at": time.time()})
        )
        env = dict(
            os.environ,
            DLRBVP_TEST_DATABASE=name,
            DLRBVP_DEV_CREDENTIALS=str(RUNTIME / "credentials.json"),
        )
        run([sys.executable, "-m", "pytest", *args.pytest_args], cwd=API, env=env)
        print(f"Synthetic test database {name} retained; no databases were dropped.")


if __name__ == "__main__":
    try:
        main()
    except (psycopg.Error, subprocess.CalledProcessError) as error:
        # Avoid connection strings, SQL parameters and generated secrets in output.
        print(
            f"Database operation failed ({type(error).__name__}); inspect restricted local state.",
            file=sys.stderr,
        )
        sys.exit(1)
    except (OSError, ValueError) as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
