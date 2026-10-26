"""Synthetic PR2-M1 identity seed: accounts, memberships, scopes and grants.

    python -m app.ops.identity_seed

Runs after the Keycloak provisioner (Compose one-shot `identity-seed`). For each
synthetic staff user in `app.db.identity_fixtures.STAFF` it resolves the Keycloak
subject through the API's service-account client, then creates - once - the registry
account, each membership, its scopes and its grants. Idempotent: a second run changes
nothing and says so. It never ends, revokes or edits anything (administration does that,
with an audit trail), so a change made through the API is not undone by a re-run.

Every row it creates is audited with the actor `system`. Refuses to run outside
prototype mode. EVERYTHING HERE IS SYNTHETIC.
"""

from __future__ import annotations

import asyncio
import sys

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.core.errors import DomainError
from app.db.identity_fixtures import ORGANIZATIONS, STAFF
from app.integrations.keycloak_admin import KeycloakAdminClient
from app.repositories import identity as repo
from app.services import audit
from app.services.authorization import ROLE_GRANTABLE, parse_permission


def log(message: str) -> None:
    print(f"identity-seed: {message}", flush=True)


async def seed(session: AsyncSession, kc: KeycloakAdminClient) -> tuple[int, list[str]]:
    """Create what is missing. Returns (changes, problems)."""
    changes = 0
    problems: list[str] = []
    async with session.begin():
        for spec in ORGANIZATIONS:
            org_id, created = await repo.upsert_organization(
                session,
                code=spec.code,
                name=spec.name,
                organization_type=spec.organization_type,
                district_code=spec.district_code,
                parent_code=spec.parent_code,
            )
            if created:
                changes += 1
                log(f"CHANGED  organization {spec.code} created")
                await audit.record_system(
                    session,
                    "ORGANIZATION_CREATED",
                    "ORGANIZATION",
                    org_id,
                    details={"code": spec.code, "seed": "identity"},
                    new_state={"type": spec.organization_type},
                )

    for staff in STAFF:
        user = await kc.find_user(staff.username)
        if user is None:
            problems.append(f"Keycloak user '{staff.username}' does not exist (run keycloak-init)")
            continue
        async with session.begin():
            account_id, created = await repo.ensure_account(
                session, subject=user.id, username=user.username, display_name=user.display_name
            )
            if created:
                changes += 1
                log(f"CHANGED  account {staff.username} created")
                await audit.record_system(
                    session,
                    "USER_ACCOUNT_REGISTERED",
                    "USER_ACCOUNT",
                    account_id,
                    details={"username": staff.username, "seed": "identity"},
                    new_state={"accountStatus": "ACTIVE"},
                )
            for a in staff.assignments:
                organization = await repo.get_organization_by_code(session, a.organization_code)
                if organization is None:
                    problems.append(f"organization {a.organization_code} missing")
                    continue
                membership_id = await repo.find_active_membership(
                    session, account_id, organization.id, a.role
                )
                if membership_id is None:
                    membership_id = await repo.insert_membership(
                        session,
                        account_id=account_id,
                        organization_id=organization.id,
                        role=a.role,
                        reason="Synthetic PR2-M1 identity seed.",
                        actor_subject=audit.SYSTEM_SUBJECT,
                    )
                    changes += 1
                    log(f"CHANGED  {staff.username}: {a.role} in {a.organization_code}")
                    await audit.record_system(
                        session,
                        "USER_MEMBERSHIP_CREATED",
                        "USER_MEMBERSHIP",
                        membership_id,
                        details={
                            "username": staff.username,
                            "organization": a.organization_code,
                            "role": a.role,
                            "seed": "identity",
                        },
                        new_state={"role": a.role, "organization": a.organization_code},
                    )
                for scope in a.scopes:
                    level = "NATIONAL" if scope == "NATIONAL" else "DISTRICT"
                    district_id = None
                    if level == "DISTRICT":
                        geography = await repo.list_reference_geography(session)
                        match = [d for d in geography["districts"] if d["code"] == scope]
                        if not match:
                            problems.append(f"district {scope} missing")
                            continue
                        district_id = match[0]["id"]
                    if await repo.find_active_scope(
                        session, membership_id, level, district_id, None, None
                    ):
                        continue
                    scope_id = await repo.insert_scope(
                        session,
                        membership_id=membership_id,
                        level=level,
                        district_id=district_id,
                        area_id=None,
                        community_id=None,
                        reason="Synthetic PR2-M1 identity seed.",
                        actor_subject=audit.SYSTEM_SUBJECT,
                    )
                    changes += 1
                    log(f"CHANGED  {staff.username}: scope {level} {scope}")
                    await audit.record_system(
                        session,
                        "MEMBERSHIP_SCOPE_ADDED",
                        "MEMBERSHIP_SCOPE",
                        scope_id,
                        details={"username": staff.username, "seed": "identity"},
                        new_state={"level": level, "district": scope},
                    )
                for permission in a.grants:
                    parsed = parse_permission(permission)
                    if parsed is None or parsed not in ROLE_GRANTABLE.get(a.role, frozenset()):
                        problems.append(
                            f"{staff.username}: {permission} is not grantable to {a.role}"
                        )
                        continue
                    if await repo.find_active_grant(session, membership_id, parsed.value):
                        continue
                    grant_id = await repo.insert_grant(
                        session,
                        membership_id=membership_id,
                        permission=parsed.value,
                        reason="Synthetic PR2-M1 identity seed.",
                        actor_subject=audit.SYSTEM_SUBJECT,
                    )
                    changes += 1
                    log(f"CHANGED  {staff.username}: grant {parsed.value}")
                    await audit.record_system(
                        session,
                        "PERMISSION_GRANTED",
                        "PERMISSION_GRANT",
                        grant_id,
                        details={"username": staff.username, "seed": "identity"},
                        new_state={"permission": parsed.value},
                    )
    return changes, problems


async def main() -> int:
    settings = get_settings()
    if not settings.is_prototype:
        print("identity-seed: refused - not a prototype environment", file=sys.stderr)
        return 2
    kc = KeycloakAdminClient(settings)
    if not kc.configured:
        print(
            "identity-seed: FATAL KEYCLOAK_ADMIN_SERVICE_CLIENT_SECRET is not set", file=sys.stderr
        )
        return 2
    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    try:
        factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
        async with factory() as session:
            try:
                changes, problems = await seed(session, kc)
            except DomainError as exc:
                print(f"identity-seed: FATAL {exc.code}: {exc.safe_message}", file=sys.stderr)
                return 1
    finally:
        await engine.dispose()
    log(f"changes applied: {changes}")
    if problems:
        for p in problems:
            print(f"identity-seed: PROBLEM  {p}", file=sys.stderr)
        return 1
    log("identity seed verified. PROTOTYPE: synthetic accounts only.")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
