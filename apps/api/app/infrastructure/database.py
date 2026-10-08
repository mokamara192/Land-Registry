import hashlib
import hmac
import json
import time
from uuid import uuid4

from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError, SQLAlchemyError

from app.core.config import Settings
from app.core.errors import ServiceError, unavailable
from app.modules.identity.tokens import Identity

SCHEMA_HEAD = "0017_citizen_projection"


def sign_context(
    connection,
    identity: Identity,
    key_id: str,
    key: bytes,
    *,
    field_observation: dict | None = None,
) -> tuple[str, str]:
    pid, tx, database = connection.execute(
        text("SELECT pg_backend_pid(), pg_current_xact_id()::text, current_database()")
    ).one()
    now = int(time.time())
    payload = json.dumps(
        dict(
            pid=pid,
            tx=tx,
            database=database,
            key_id=key_id,
            issuer=identity.issuer,
            subject=identity.subject,
            iat=now,
            exp=now + 60,
            nonce=uuid4().hex,
            session_id=identity.session_id,
            auth_time=identity.auth_time,
            methods=identity.methods,
            assurance_at=identity.assurance_at,
            **({"fieldObservation": field_observation} if field_observation is not None else {}),
        ),
        sort_keys=True,
        separators=(",", ":"),
    )
    return payload, hmac.new(key, payload.encode(), hashlib.sha256).hexdigest()


class Database:
    def __init__(self, settings: Settings):
        self.key, self.key_id = settings.context_key(), settings.context_key_id
        self.engine = create_engine(
            settings.database_url.get_secret_value(),
            pool_size=5,
            max_overflow=5,
            pool_timeout=5,
            pool_pre_ping=True,
            hide_parameters=True,
            isolation_level="READ COMMITTED",
            connect_args={
                "connect_timeout": 5,
                "options": "-c statement_timeout=5000 -c lock_timeout=2000",
            },
        )

    def close(self):
        self.engine.dispose()

    def ready(self):
        try:
            with self.engine.connect() as connection:
                role = connection.execute(
                    text(
                        "SELECT current_user, rolsuper, rolbypassrls, "
                        "pg_has_role(current_user,'dlrbvp_owner','MEMBER'), "
                        "pg_has_role(current_user,'dlrbvp_guard','MEMBER'), "
                        "pg_has_role(current_user,'dlrbvp_identity','MEMBER'), "
                        "pg_has_role(current_user,'dlrbvp_gis','MEMBER'), "
                        "pg_has_role(current_user,'dlrbvp_registration','MEMBER'), "
                        "pg_has_role(current_user,'dlrbvp_field','MEMBER'), "
                        "pg_has_role(current_user,'dlrbvp_citizen','MEMBER') "
                        "FROM pg_roles WHERE rolname=current_user"
                    )
                ).one()
                version = connection.execute(
                    text("SELECT version_num FROM foundation.alembic_version")
                ).scalar_one()
                if (
                    tuple(role)
                    != (
                        "dlrbvp_api",
                        False,
                        False,
                        False,
                        False,
                        False,
                        False,
                        False,
                        False,
                        False,
                    )
                    or version != SCHEMA_HEAD
                ):
                    raise unavailable()
        except SQLAlchemyError as error:
            raise unavailable() from error

    def principal(self, identity: Identity, permission: str | None = None) -> dict:
        try:
            with self.engine.begin() as connection:
                payload, mac = sign_context(connection, identity, self.key_id, self.key)
                connection.execute(
                    text("SELECT foundation.bind_context(:payload,:mac)"),
                    dict(payload=payload, mac=mac),
                )
                row = connection.execute(
                    text(
                        "SELECT id, principal_kind, authorization_version "
                        "FROM iam.users WHERE issuer=:issuer AND subject=:subject"
                    ),
                    dict(issuer=identity.issuer, subject=identity.subject),
                ).one_or_none()
                if row is None:
                    raise ServiceError(403, "ACCESS_DENIED", "Access is not permitted.")
                if (
                    permission
                    and not connection.execute(
                        text("SELECT foundation.has_permission(:action, 'ADMINISTRATION', NULL)"),
                        dict(action=permission),
                    ).scalar_one()
                ):
                    raise ServiceError(403, "ACCESS_DENIED", "Access is not permitted.")
                return dict(
                    id=str(row.id),
                    principalKind=row.principal_kind,
                    authorizationVersion=str(row.authorization_version),
                )
        except DBAPIError as error:
            if getattr(error.orig, "sqlstate", None) == "28000":
                raise ServiceError(403, "ACCESS_DENIED", "Access is not permitted.") from error
            raise unavailable() from error
