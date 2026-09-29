"""One short authenticated database transaction; no external calls under locks."""

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.errors import ServiceError, unavailable
from app.infrastructure.database import sign_context


def execute(database, identity, statement, parameters):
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
                403, "PARCEL_ACCESS_DENIED", "Parcel access is not permitted."
            ) from error
        if code in {"23505", "40001", "40P01"}:
            raise ServiceError(
                409, "PARCEL_CONFLICT", "The command conflicts with current parcel state."
            ) from error
        if code.startswith("22") or code in {"23514", "23503", "23502"}:
            raise ServiceError(
                422, "INVALID_PARCEL", "The parcel or geometry request is invalid."
            ) from error
        raise unavailable() from error
