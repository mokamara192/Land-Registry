"""Schema revision the running code expects.

Readiness compares this with `alembic_version` in the live database, so an API
started against an un-migrated or out-of-date database reports not-ready rather
than failing on its first query. A test asserts this equals Alembic's head, so
the two cannot drift.
"""

from __future__ import annotations

EXPECTED_SCHEMA_REVISION = "0005_m4_legacy_reference_guard"
