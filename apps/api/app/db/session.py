"""Async database engine, session management and live-schema revision checks.

PR1-M3 adds its tables through Alembic; `app.db.schema.EXPECTED_SCHEMA_REVISION`
is checked by readiness so a stale API/image/schema combination is never silently
reported as ready.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import Settings

_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def init_engine(settings: Settings) -> AsyncEngine:
    """Create the process-wide async engine. Idempotent."""
    global _engine, _session_factory
    if _engine is None:
        _engine = create_async_engine(
            settings.database_url,
            pool_pre_ping=True,
            pool_size=5,
            max_overflow=5,
            echo=False,
        )
        _session_factory = async_sessionmaker(
            _engine,
            expire_on_commit=False,
            autoflush=False,
        )
    return _engine


def get_engine() -> AsyncEngine:
    if _engine is None:
        raise RuntimeError("Database engine not initialised. Call init_engine() at startup.")
    return _engine


def session_factory() -> async_sessionmaker[AsyncSession]:
    """The process-wide session factory (workers open their own sessions)."""
    if _session_factory is None:
        raise RuntimeError("Session factory not initialised. Call init_engine() at startup.")
    return _session_factory


async def dispose_engine() -> None:
    """Release pooled connections on shutdown."""
    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
        _engine = None
        _session_factory = None


async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency yielding a database session."""
    if _session_factory is None:
        raise RuntimeError("Session factory not initialised. Call init_engine() at startup.")
    async with _session_factory() as session:
        yield session
