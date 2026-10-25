"""Read-only release-validation tooling (PR1-M10).

    python -m app.ops.integrity_check     impossible-state checks against PostgreSQL
    python -m app.ops.ledger_scan         verify every anchored record against Fabric

Nothing in this package changes data. Both tools run inside the API image on
the compose network, e.g.

    docker compose --profile core exec api python -m app.ops.integrity_check
"""
