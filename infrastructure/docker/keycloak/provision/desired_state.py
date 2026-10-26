"""Desired state of the SL-DLRBVP Keycloak realm.

The provisioner reconciles Keycloak towards this. Keeping it declarative and in
one place means "what should be true" is reviewable without reading the
reconciliation logic.
"""

from __future__ import annotations

from dataclasses import dataclass, field

#: The five authenticated PR1 roles.
#:
#: There is no `public` role, and there must never be one: Public is the absence
#: of authentication, not a role. Inventing one to reach a count of six would
#: make an unauthenticated visitor look like a privilege holder.
APPLICATION_ROLES: tuple[str, ...] = (
    "citizen",
    "surveyor",
    "land_officer",
    "district_admin",
    "national_admin",
)

#: Built-in Keycloak client scopes that interactive clients must have as
#: DEFAULT scopes.
#:
#: `roles` is the one that matters most and the easiest to miss: without it a
#: token carries no `realm_access.roles`, so every role check sees a user with
#: no roles. Tokens are still issued happily, they simply authorise nothing.
REQUIRED_DEFAULT_SCOPES: tuple[str, ...] = (
    "basic",
    "acr",
    "profile",
    "email",
    "roles",
    "web-origins",
)


@dataclass(frozen=True)
class ClientSpec:
    """Desired configuration for one OIDC client."""

    client_id: str
    #: Interactive clients issue user tokens and therefore need user-facing
    #: scopes and role scope mappings. A bearer-only resource server does not.
    interactive: bool
    #: Environment variable holding the confidential client secret, if any.
    secret_env: str | None = None
    #: Realm roles this client is permitted to include in its tokens.
    #: Empty for a resource server.
    permitted_realm_roles: tuple[str, ...] = ()
    description: str = ""
    #: Where the login theme's "Back to the portal" link points. None leaves the
    #: client's base URL unmanaged.
    base_url: str | None = None


CLIENTS: tuple[ClientSpec, ...] = (
    ClientSpec(
        client_id="sl-dlrbvp-api",
        interactive=False,
        # A bearer-only client validates tokens and never mints them, so it gets
        # no user-facing client scopes and no role scope mappings. Configuring
        # it like an interactive client would be cargo-culting.
        description="Bearer-only resource server",
    ),
    ClientSpec(
        client_id="sl-dlrbvp-web",
        interactive=True,
        secret_env="KEYCLOAK_WEB_CLIENT_SECRET",
        # One client serves every officer and administrator, and the same client
        # also serves a citizen who signs in to the portal. Different users of
        # the same client legitimately hold different roles, so all five are
        # permitted here. The token still only ever carries the roles the
        # individual user actually holds.
        permitted_realm_roles=APPLICATION_ROLES,
        description="Confidential web portal (Authorization Code + PKCE, server-side exchange)",
        # Matches the hard-coded localhost redirect URIs in the realm import.
        base_url="http://localhost:3000/",
    ),
    ClientSpec(
        client_id="sl-dlrbvp-mobile",
        interactive=True,
        secret_env=None,  # public client, no secret
        permitted_realm_roles=APPLICATION_ROLES,
        description="Public mobile client (Authorization Code + PKCE, no secret)",
    ),
    ClientSpec(
        client_id="sl-dlrbvp-test-harness",
        interactive=True,
        secret_env="KEYCLOAK_TEST_CLIENT_SECRET",
        permitted_realm_roles=APPLICATION_ROLES,
        description="PROTOTYPE ONLY: automated auth tests. Delete before any real deployment.",
    ),
)


@dataclass(frozen=True)
class UserSpec:
    """A synthetic test user.

    These exist so PR1-M2 can be verified: every role must be shown to log in
    and receive exactly its own permissions. The full demo dataset is PR1-M10.

    Names are invented. `.invalid` is a reserved TLD (RFC 2606), so these
    addresses can never route anywhere.
    """

    username: str
    first_name: str
    last_name: str
    #: Realm roles to assign. Empty means the user must end up with NO
    #: application role, which requires stripping the default-roles composite.
    roles: tuple[str, ...] = ()
    email: str | None = None

    @property
    def email_address(self) -> str:
        return self.email or f"{self.username}@prototype.invalid"


USERS: tuple[UserSpec, ...] = (
    UserSpec("aminata.citizen", "Aminata", "Sesay", ("citizen",)),
    UserSpec("ibrahim.citizen", "Ibrahim", "Turay", ("citizen",)),
    UserSpec("musa.surveyor", "Musa", "Bangura", ("surveyor",)),
    UserSpec("fatmata.officer", "Fatmata", "Koroma", ("land_officer",)),
    UserSpec("saidu.district", "Saidu", "Jalloh", ("district_admin",)),
    UserSpec("admin.national", "Nationa", "Admin", ("national_admin",)),
    # Holds no application role, to prove that authentication alone grants
    # nothing. The default-roles composite includes `citizen`, so it has to be
    # stripped explicitly or this user would silently be a citizen and the
    # negative tests would prove the opposite of what they claim.
    UserSpec("noroles.test", "No", "Roles", ()),
)


@dataclass(frozen=True)
class RealmSpec:
    """Realm-level expectations."""

    name: str = "sl-dlrbvp"
    #: Login theme mounted at /opt/keycloak/themes/sl-dlrbvp. Presentation only:
    #: the credential form remains Keycloak's own (ADR-0005).
    login_theme: str = "sl-dlrbvp"
    roles: tuple[str, ...] = APPLICATION_ROLES
    #: Scopes Keycloak attaches to NEWLY CREATED clients. Verified and reported,
    #: but deliberately NOT what M2 acceptance rests on: acceptance depends on
    #: the scopes actually attached to the existing clients.
    expected_realm_default_scopes: tuple[str, ...] = REQUIRED_DEFAULT_SCOPES
    clients: tuple[ClientSpec, ...] = field(default=CLIENTS)
    users: tuple[UserSpec, ...] = field(default=USERS)


REALM = RealmSpec()
