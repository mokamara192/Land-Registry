"""Fixed guarded SQL inside the shared authenticated transaction boundary."""

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.errors import ServiceError, unavailable
from app.infrastructure.database import sign_context


def execute(database, identity, statement: str, parameters: dict) -> dict:
    try:
        with database.engine.begin() as connection:
            payload, mac = sign_context(connection, identity, database.key_id, database.key)
            connection.execute(
                text("SELECT foundation.bind_context(:payload,:mac)"),
                dict(payload=payload, mac=mac),
            )
            return connection.execute(text(statement), parameters).scalar_one()
    except DBAPIError as error:
        code = getattr(error.orig, "sqlstate", "") or ""
        if code in {"28000", "42501"}:
            raise ServiceError(
                403, "CITIZEN_ACCESS_DENIED", "Citizen access is not permitted."
            ) from error
        if code in {"23503", "23505", "40001", "40P01"}:
            raise ServiceError(
                409, "CITIZEN_CONFLICT", "The request conflicts with current registry state."
            ) from error
        if code.startswith("22") or code in {"23502", "23514"}:
            raise ServiceError(
                422, "INVALID_CITIZEN_REQUEST", "The citizen request is invalid."
            ) from error
        raise unavailable() from error
