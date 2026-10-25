#!/usr/bin/env python3
"""PostgreSQL backup, restore and comparison for the PR1 registry database (PR1-M10).

Cross-platform: Python 3.10+ standard library and the Docker CLI. Every
PostgreSQL command runs INSIDE the `postgis` container over its local socket,
using that container's own POSTGRES_USER / POSTGRES_DB, so no database
credential appears on a host command line.

    python infrastructure/scripts/db_backup.py backup  --out DIR [--quiesce]
    python infrastructure/scripts/db_backup.py restore --dump FILE --target-db NAME [--replace]
    python infrastructure/scripts/db_backup.py compare --target-db NAME --manifest FILE
    python infrastructure/scripts/db_backup.py drop    --target-db NAME

backup   pg_dump -Fc of the registry database into DIR (which must be OUTSIDE the
         repository), plus `<name>.manifest.json`: timestamp, size, SHA-256,
         Alembic revision and a per-table row count and content fingerprint.
         --quiesce stops api, anchor-worker and web for the dump so the
         fingerprints describe exactly the dumped state, then starts them again.
restore  pg_restore into a SEPARATE database (default) and compare it with the
         manifest next to the dump. --replace drops TARGET first.
         Restoring over the live registry database is refused unless
         --replace-live-database is also given: that is the destructive demo
         reset (docs/prototype/DEMO-GUIDE.md), and it stops api, anchor-worker
         and web while it runs.
compare  fingerprint TARGET and compare it with a manifest.
drop     drop a disposable restore database (never the live one).

Fabric is not touched. Restoring an older database keeps every ledger anchor
the dump refers to verifiable (the ledger is append-only and kept); records
anchored after the dump simply have no database row any more.

Exit codes: 0 success, 1 failure or mismatch, 2 usage error.
PROTOTYPE: synthetic data only. Backups are development artefacts.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import subprocess
import sys
import time
from datetime import UTC, datetime

ROOT = pathlib.Path(__file__).resolve().parents[2]
WRITERS = ("api", "anchor-worker", "web")

#: Tables whose row count and full content fingerprint prove a lossless restore.
TABLES = (
    "districts",
    "communities",
    "persons",
    "citizen_profiles",
    "registration_applications",
    "application_documents",
    "application_events",
    "surveys",
    "survey_points",
    "survey_photos",
    "survey_reviews",
    "registration_decisions",
    "parcels",
    "ownership_interests",
    "ownership_history",
    "registration_anchors",
    "blockchain_transactions",
    "certificates",
    "certificate_ledger_events",
    "certificate_events",
    "ownership_transfers",
    "ownership_transfer_decisions",
    "ownership_transfer_events",
    "transfer_anchors",
    "audit_events",
)


def run(cmd: list[str], *, check: bool = True, capture: bool = True) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, cwd=ROOT, capture_output=capture, text=True)
    if check and proc.returncode != 0:
        tail = ((proc.stderr or "") + (proc.stdout or ""))[-600:]
        sys.exit(f"command failed ({proc.returncode}): {' '.join(cmd[:6])} ...\n{tail}")
    return proc


def pg(shell: str, *, check: bool = True) -> subprocess.CompletedProcess:
    """Run a shell snippet inside the postgis container (its env holds user and db)."""
    return run(
        ["docker", "compose", "--profile", "core", "exec", "-T", "postgis", "sh", "-c", shell],
        check=check,
    )


def live_db() -> str:
    return pg('printf %s "$POSTGRES_DB"').stdout.strip()


def psql_value(db: str, sql: str) -> str:
    safe = sql.replace("'", "'\"'\"'")
    out = pg(f"psql -U \"$POSTGRES_USER\" -d '{db}' -X -tA -v ON_ERROR_STOP=1 -c '{safe}'")
    return out.stdout.strip()


def fingerprint(db: str) -> dict[str, object]:
    revision = psql_value(db, "SELECT version_num FROM alembic_version")
    tables: dict[str, dict[str, object]] = {}
    for table in TABLES:
        exists = psql_value(db, f"SELECT to_regclass('public.{table}') IS NOT NULL")
        if exists != "t":
            continue
        row = psql_value(
            db,
            f"SELECT count(*) || ' ' || coalesce(md5(string_agg(t::text, '|' ORDER BY t::text)), '-')"
            f" FROM {table} t",
        )
        count, digest = row.split(" ", 1)
        tables[table] = {"rows": int(count), "md5": digest}
    invalid = psql_value(db, "SELECT count(*) FROM parcels WHERE NOT ST_IsValid(geometry)")
    postgis = psql_value(db, "SELECT postgis_lib_version()")
    return {
        "alembicRevision": revision,
        "postgisVersion": postgis,
        "invalidParcelGeometries": int(invalid),
        "tables": tables,
    }


def sha256_file(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def outside_repo(path: pathlib.Path) -> bool:
    try:
        path.resolve().relative_to(ROOT)
    except ValueError:
        return True
    return False


def compose_writers(action: str) -> None:
    """Stop or start exactly the writer containers.

    `docker compose start` also starts the services' dependencies, which re-runs the
    one-shot `db-migrate` container; when that re-run failed, Compose did not start
    `web` again (PR1-M10 finding F10). `up -d --no-deps --no-recreate` starts the same
    stopped containers and touches nothing else.
    """
    base = ["docker", "compose", "--profile", "core", "--profile", "fabric"]
    if action == "stop":
        cmd = [*base, "stop", *WRITERS]
    else:
        cmd = [*base, "up", "-d", "--no-deps", "--no-recreate", *WRITERS]
    proc = run(cmd, check=False, capture=True)
    if proc.returncode != 0:
        tail = ((proc.stderr or "") + (proc.stdout or ""))[-400:]
        print(f"WARNING: writers {action} exited {proc.returncode}: {tail}", flush=True)


def cmd_backup(args: argparse.Namespace) -> int:
    out = pathlib.Path(args.out)
    if not outside_repo(out):
        sys.exit("refusing to write a database dump inside the repository; choose a path outside it")
    out.mkdir(parents=True, exist_ok=True)
    db = live_db()
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    name = f"{args.label}-{stamp}"
    container_path = f"/tmp/{name}.dump"
    if args.quiesce:
        print("quiescing writers:", ", ".join(WRITERS), flush=True)
        compose_writers("stop")
    try:
        started = time.monotonic()
        pg(f"pg_dump -U \"$POSTGRES_USER\" -d '{db}' -Fc -Z 6 -f {container_path}")
        prints = fingerprint(db)
        dump_seconds = round(time.monotonic() - started, 1)
    finally:
        if args.quiesce:
            print("restarting writers", flush=True)
            compose_writers("start")
    target = out / f"{name}.dump"
    run(["docker", "compose", "--profile", "core", "cp", f"postgis:{container_path}", str(target)])
    pg(f"rm -f {container_path}", check=False)
    manifest = {
        "kind": "sl-dlrbvp/pr1-db-backup/v1",
        "createdAt": datetime.now(UTC).isoformat(timespec="seconds"),
        "database": db,
        "format": "pg_dump custom (-Fc)",
        "file": target.name,
        "sizeBytes": target.stat().st_size,
        "sha256": sha256_file(target),
        "quiesced": bool(args.quiesce),
        "dumpSeconds": dump_seconds,
        **prints,
    }
    (out / f"{name}.manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"backup written: {target}")
    print(f"  size={manifest['sizeBytes']} sha256={manifest['sha256']}")
    print(f"  alembic={manifest['alembicRevision']} tables={len(prints['tables'])}")
    return 0


def compare(db: str, manifest: dict[str, object]) -> int:
    now = fingerprint(db)
    failures = []
    if now["alembicRevision"] != manifest["alembicRevision"]:
        failures.append(f"alembic {now['alembicRevision']} != {manifest['alembicRevision']}")
    if now["invalidParcelGeometries"] != 0:
        failures.append(f"{now['invalidParcelGeometries']} invalid parcel geometries")
    expected = manifest["tables"]
    assert isinstance(expected, dict)
    got = now["tables"]
    assert isinstance(got, dict)
    for table, want in expected.items():
        have = got.get(table)
        if have != want:
            failures.append(f"{table}: restored {have} != backup {want}")
        else:
            print(f"  PASS  {table}: {want['rows']} rows, content fingerprint identical")
    print(f"  INFO  alembic revision {now['alembicRevision']}, PostGIS {now['postgisVersion']}")
    for failure in failures:
        print(f"  FAIL  {failure}")
    print(f"COMPARE {'PASSED' if not failures else 'FAILED'} - {len(expected)} tables")
    return 0 if not failures else 1


def cmd_restore(args: argparse.Namespace) -> int:
    dump = pathlib.Path(args.dump)
    if not dump.is_file():
        sys.exit(f"no such dump: {dump}")
    target = args.target_db
    if not target.replace("_", "").isalnum():
        sys.exit("target database name must be alphanumeric/underscore")
    live = live_db()
    replacing_live = target == live
    if replacing_live and not args.replace_live_database:
        sys.exit(
            f"refusing to restore over the live registry database {live!r}. This DESTROYS its "
            "current content. Use --replace --replace-live-database only for a deliberate demo reset."
        )
    manifest_path = dump.with_name(dump.name.removesuffix(".dump") + ".manifest.json")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.is_file() else None
    if manifest is not None and sha256_file(dump) != manifest["sha256"]:
        sys.exit("dump SHA-256 does not match its manifest; refusing to restore a changed file")
    exists = psql_value("postgres", f"SELECT count(*) FROM pg_database WHERE datname = '{target}'")
    if exists == "1" and not args.replace:
        sys.exit(f"database {target!r} exists; pass --replace to drop and recreate it")
    container_path = f"/tmp/restore-{os.getpid()}.dump"
    run(["docker", "compose", "--profile", "core", "cp", str(dump), f"postgis:{container_path}"])
    if replacing_live:
        print("*** DEMO RESET: replacing the live registry database; stopping writers ***")
        compose_writers("stop")
    try:
        if exists == "1":
            pg(f"psql -U \"$POSTGRES_USER\" -d postgres -X -v ON_ERROR_STOP=1 "
               f"-c 'DROP DATABASE \"{target}\" WITH (FORCE)'")
        pg(f"createdb -U \"$POSTGRES_USER\" -T template0 -E UTF8 --locale=C '{target}'")
        started = time.monotonic()
        pg(f"pg_restore -U \"$POSTGRES_USER\" -d '{target}' --no-owner --exit-on-error {container_path}")
        print(f"restored {dump.name} into {target} in {time.monotonic() - started:.1f} s")
    finally:
        pg(f"rm -f {container_path}", check=False)
        if replacing_live:
            compose_writers("start")
    if manifest is None:
        print("no manifest next to the dump; restored without comparison")
        return 0
    return compare(target, manifest)


def cmd_compare(args: argparse.Namespace) -> int:
    manifest = json.loads(pathlib.Path(args.manifest).read_text(encoding="utf-8"))
    return compare(args.target_db, manifest)


def cmd_drop(args: argparse.Namespace) -> int:
    if args.target_db == live_db():
        sys.exit("refusing to drop the live registry database")
    pg(f"psql -U \"$POSTGRES_USER\" -d postgres -X -v ON_ERROR_STOP=1 "
       f"-c 'DROP DATABASE IF EXISTS \"{args.target_db}\" WITH (FORCE)'")
    print(f"dropped {args.target_db}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__.splitlines()[0], formatter_class=argparse.RawTextHelpFormatter
    )
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("backup")
    b.add_argument("--out", required=True, help="directory OUTSIDE the repository")
    b.add_argument("--label", default="sl_dlrbvp")
    b.add_argument("--quiesce", action="store_true", help="stop api/anchor-worker/web during the dump")
    b.set_defaults(handler=cmd_backup)
    r = sub.add_parser("restore")
    r.add_argument("--dump", required=True)
    r.add_argument("--target-db", required=True)
    r.add_argument("--replace", action="store_true", help="drop TARGET first if it exists")
    r.add_argument("--replace-live-database", action="store_true", help="DESTRUCTIVE demo reset")
    r.set_defaults(handler=cmd_restore)
    c = sub.add_parser("compare")
    c.add_argument("--target-db", required=True)
    c.add_argument("--manifest", required=True)
    c.set_defaults(handler=cmd_compare)
    d = sub.add_parser("drop")
    d.add_argument("--target-db", required=True)
    d.set_defaults(handler=cmd_drop)
    args = parser.parse_args(argv)
    return int(args.handler(args))


if __name__ == "__main__":
    sys.exit(main())
