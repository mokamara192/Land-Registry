"""Shared plumbing for the PR2-M3 resurvey, boundary-proposal, field-evidence and GIS
services: a sanitised error type, request fingerprints, text and key validation,
database-error translation (SoD refusals from PostgreSQL become 403) and refusal audit.
No business rule lives here.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID

from fastapi import status
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.authz.context import Jurisdiction
from app.authz.resolver import ResourceKind, resolve_in_transaction
from app.core.errors import DomainError
from app.core.security import AuthorizationError, OutsideJurisdictionError, Principal
from app.db.errors import pg_attribute, translate_db_error
from app.services import audit
from app.services.authorization import Capability

MAX_TEXT = 2000
MAX_KEY = 200


class M3Error(DomainError):
    """A sanitised PR2-M3 refusal with a stable lower-snake-case code."""

    code = "m3_error"
    http_status = status.HTTP_409_CONFLICT

    def __init__(
        self,
        code: str,
        message: str,
        *,
        http_status: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.code = code
        if http_status is not None:
            self.http_status = http_status
        super().__init__(message, details=details)


def err(code: str, message: str, http_status: int = 409, **details: Any) -> M3Error:
    return M3Error(code, message, http_status=http_status, details=details or None)


def fingerprint(value: dict[str, Any]) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode()
    return hashlib.sha256(encoded).hexdigest()


def clean(value: str | None, *, required: str | None = None) -> str | None:
    """Trimmed text or None; `required` names the field when a value must be present."""
    cleaned = value.strip() if value is not None else ""
    if not cleaned:
        if required is not None:
            raise err("reason_required", f"{required} is required.", 422)
        return None
    if len(cleaned) > MAX_TEXT:
        raise err("text_too_long", f"Text fields are limited to {MAX_TEXT} characters.", 422)
    return cleaned


def require_key(key: str) -> None:
    if not key.strip() or len(key) > MAX_KEY:
        raise err("idempotency_key_required", "A valid Idempotency-Key is required.", 422)


async def guarded[T](coro: Awaitable[T]) -> T:
    """Run a write; a database refusal becomes a sanitised domain error."""
    try:
        return await coro
    except DBAPIError as exc:
        if (pg_attribute(exc, "sqlstate") or pg_attribute(exc, "pgcode")) == "42501":
            raise err(
                "separation_of_duties",
                "The database refused this actor for this record (separation of duties).",
                403,
            ) from None
        translated = translate_db_error(exc)
        if translated is None:
            raise
        raise translated from None


def require(principal: Principal, permission: Capability, where: Jurisdiction | None) -> None:
    """Defence in depth for body- or child-addressed records: permission AND scope."""
    if not principal.authz.has(permission):
        raise AuthorizationError("Your role does not permit this action.")
    if where is None or not principal.authz.covers(permission, where):
        raise OutsideJurisdictionError("This record is outside your jurisdiction.")


async def where_of(session: AsyncSession, kind: ResourceKind, resource_id: UUID) -> Jurisdiction:
    where = await resolve_in_transaction(session, kind, resource_id)
    if where is None:
        raise err("not_found", "The record was not found.", 404)
    return where


async def audited[T](
    session: AsyncSession,
    principal: Principal,
    action: str,
    resource_type: str,
    resource_id: UUID | None,
    kind: ResourceKind | None,
    permission: Capability,
    operation: Callable[[], Awaitable[T]],
) -> T:
    """Run an operation; record any refusal (with the record's district, so a scoped
    auditor sees it) in its own transaction, then re-raise."""
    try:
        return await operation()
    except DomainError as exc:
        district = None
        if kind is not None and resource_id is not None:
            try:
                if session.in_transaction():
                    await session.rollback()
                async with session.begin():
                    where = await resolve_in_transaction(session, kind, resource_id)
                district = where.district_id if where else None
            except DBAPIError:  # never mask the refusal itself
                district = None
        await audit.record_outside(
            session,
            principal,
            action,
            audit.outcome_for(exc),
            resource_type,
            resource_id,
            None,
            {"code": exc.code},
            permission=permission.value,
            district_id=district,
        )
        raise
