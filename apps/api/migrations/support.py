"""Frozen migration inputs; later catalogue edits cannot alter applied revisions."""

import hashlib
import json
from pathlib import Path

from alembic import op

ASSETS = Path(__file__).parent / "assets"


def catalogue() -> dict:
    payload = (ASSETS / "phase3-catalog-v1.json").read_bytes()
    origin = json.loads((ASSETS / "origin.json").read_text())
    if hashlib.sha256(payload).hexdigest() != origin["catalogue_sha256"]:
        raise RuntimeError("Frozen migration catalogue differs from its recorded source")
    return json.loads(payload)


def execute(statement: str) -> None:
    # Static reviewed DDL only; never interpolate application/user data here.
    op.get_bind().connection.driver_connection.execute(statement, prepare=False)


def asset(name: str) -> None:
    execute((ASSETS / name).read_text(encoding="utf-8"))


def refuse_downgrade() -> None:
    raise RuntimeError(
        "Destructive history downgrade is disabled; use reviewed roll-forward recovery"
    )
