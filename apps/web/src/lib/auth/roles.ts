/**
 * Role labels for the web portal (PR2-M1: six roles, ADR-0018).
 *
 * Roles are shown, never used to decide access. Which workspace a user lands on and
 * which pages they may open are decided from their CURRENT permissions
 * (`./permissions.ts`), and the API re-checks every request with the permission and
 * the jurisdiction of the record.
 */

/**
 * Where every "Staff sign in" link points: straight to the OIDC login route, which
 * redirects to the SL-DLRBVP-branded Keycloak form and then to /portal. The portal
 * never renders or receives a password (ADR-0005). /sign-in remains for sign-in
 * errors, protected-page redirects and the already-signed-in state.
 */
export const STAFF_SIGN_IN_HREF = '/api/auth/login';

export interface RoleDescriptor {
  readonly role: string;
  readonly label: string;
  /** Whether the role works in the web portal (true) or the mobile application. */
  readonly portal: boolean;
  readonly summary: string;
}

/** Ordered from the broadest administrative scope down (mirrors the API's PRIMARY_ROLE_ORDER). */
export const ROLE_DESCRIPTORS: readonly RoleDescriptor[] = [
  {
    role: 'national_admin',
    label: 'National administrator',
    portal: true,
    summary:
      'National oversight: users, roles, memberships, jurisdictions, grants, ledger status and certificate revocation.',
  },
  {
    role: 'district_admin',
    label: 'District administrator',
    portal: true,
    summary:
      'District caseload and the surveyor and land officer memberships of the own district office.',
  },
  {
    role: 'legal_finance_compliance',
    label: 'Legal, finance and compliance',
    portal: true,
    summary:
      'Individually granted audit, reporting, compliance and finance permissions within an assigned jurisdiction.',
  },
  {
    role: 'land_officer',
    label: 'Land officer',
    portal: true,
    summary:
      'Review applications and surveys in the assigned district; registration powers are separate grants.',
  },
  {
    role: 'surveyor',
    label: 'Surveyor',
    portal: false,
    summary: 'Field capture in the mobile application.',
  },
  {
    role: 'citizen',
    label: 'Citizen',
    portal: false,
    summary: 'Applications and holdings in the mobile application.',
  },
];

/** Human-readable label for a role key (falls back to the key with spaces). */
export function roleLabel(role: string | null): string {
  if (role === null) {
    return 'No application role';
  }
  return ROLE_DESCRIPTORS.find((d) => d.role === role)?.label ?? role.replaceAll('_', ' ');
}

/** True when one of the roles normally works in the web portal (wording only). */
export function hasPortalRole(roles: readonly string[]): boolean {
  return ROLE_DESCRIPTORS.some((d) => d.portal && roles.includes(d.role));
}
