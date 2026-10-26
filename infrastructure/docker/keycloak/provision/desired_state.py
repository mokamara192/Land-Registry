"""Desired state of the SL-DLRBVP Keycloak realm.

The provisioner reconciles Keycloak towards this. Keeping it declarative and in
one place means "what should be true" is reviewable without reading the
reconciliation logic.
"""

from __future__ import annotations

from dataclasses import dataclass, field

#: The six authenticated roles (PR2-M1, ADR-0018).
#:
#: There is no `public` role, and there must never be one: Public is the absence
#: of authentication, not a role. Job titles (registrar, cashier, auditor, QA
#: surveyor) are permission grants held in PostgreSQL, never extra realm roles.
APPLICATION_ROLES: tuple[str, ...] = (
    "citizen",
    "surveyor",
    "land_officer",
    "district_admin",
    "legal_finance_compliance",
    "national_admin",
)

#: Descriptions used when the provisioner has to create a role the realm import
#: did not (an existing realm is never re-imported).
ROLE_DESCRIPTIONS: dict[str, str] = {
    "legal_finance_compliance": (
        "Legal / Finance / Compliance Officer (PR2). One role with modular permissions "
        "granted per membership: legal, finance, valuation or audit/compliance."
    ),
}

#: `realm-management` client roles held by the API's service account. Exactly these:
#: view, search and manage users (enable/disable, realm-role mappings, logout).
#: Nothing that touches clients, realm settings, roles or authorization.
ADMIN_SERVICE_CLIENT_ROLES: tuple[str, ...] = ("view-users", "query-users", "manage-users")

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
    #: PR2-M1: a confidential client that authenticates as itself (client
    #: credentials) and holds `service_account_client_roles` of `realm-management`.
    service_account: bool = False
    service_account_client_roles: tuple[str, ...] = ()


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
    ClientSpec(
        client_id="sl-dlrbvp-admin-service",
        interactive=False,
        secret_env="KEYCLOAK_ADMIN_SERVICE_CLIENT_SECRET",
        # Issues no user tokens: no browser flow, no password grant, no realm roles.
        description=(
            "PR2-M1 server-side user administration by the API (service account). "
            "Never used by a browser or mobile client."
        ),
        service_account=True,
        service_account_client_roles=ADMIN_SERVICE_CLIENT_ROLES,
    ),
)


@dataclass(frozen=True)
class UserSpec:
    """A synthetic test user.

    These exist so every role can be shown to log in and receive exactly its own
    realm role (PR1-M2), and so jurisdiction isolation can be proven with several
    users per role across both seed districts (PR2-M1).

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
    # PR2-M1 synthetic staff for jurisdiction, granular-permission and (later)
    # maker-checker tests. Their memberships, scopes and grants are created by the
    # API's identity seed (app.ops.identity_seed), not here.
    UserSpec("officer.wau", "Abdul", "Kamara", ("land_officer",)),
    UserSpec("registrar.wau", "Mariama", "Bah", ("land_officer",)),
    UserSpec("officer.war", "Joseph", "Kargbo", ("land_officer",)),
    UserSpec("district.war", "Hawa", "Fofanah", ("district_admin",)),
    UserSpec("surveyor.wau", "Alimamy", "Conteh", ("surveyor",)),
    UserSpec("surveyor.war", "Alusine", "Mansaray", ("surveyor",)),
    UserSpec("lfc.audit", "Isatu", "Sankoh", ("legal_finance_compliance",)),
    UserSpec("lfc.finance", "Foday", "Sesay", ("legal_finance_compliance",)),
    UserSpec("admin.checker", "Checker", "Admin", ("national_admin",)),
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
