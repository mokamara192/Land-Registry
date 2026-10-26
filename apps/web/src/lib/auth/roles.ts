/**
 * Role → workspace routing for the web portal.
 *
 * This decides only where the portal *sends* a user after sign-in. It is a
 * navigation convenience, not an access control: every page re-checks the role
 * with `requireAnyRole`, and the API re-checks every request regardless.
 *
 * Priority follows the API's `primary_role_of` (broadest scope first), so a
 * user holding several roles lands on the widest workspace they are entitled to.
 */

export type StaffWorkspace = '/admin' | '/officer';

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
  readonly workspace: StaffWorkspace | null;
  readonly summary: string;
}

/** Ordered from the broadest administrative scope down (mirrors the API). */
export const ROLE_DESCRIPTORS: readonly RoleDescriptor[] = [
  {
    role: 'national_admin',
    label: 'National administrator',
    workspace: '/admin',
    summary: 'National oversight, ledger anchoring status and certificate revocation.',
  },
  {
    role: 'district_admin',
    label: 'District administrator',
    workspace: '/officer',
    summary: 'Read-mostly view of district caseload, surveys and registrations.',
  },
  {
    role: 'land_officer',
    label: 'Land officer',
    workspace: '/officer',
    summary: 'Review applications and surveys, register parcels, issue certificates.',
  },
  {
    role: 'surveyor',
    label: 'Surveyor',
    workspace: null,
    summary: 'Field capture in the mobile application.',
  },
  {
    role: 'citizen',
    label: 'Citizen',
    workspace: null,
    summary: 'Applications and holdings in the mobile application.',
  },
];

/** The staff workspace a user should land on, or null if the portal has none for them. */
export function workspaceForRoles(roles: readonly string[]): StaffWorkspace | null {
  for (const descriptor of ROLE_DESCRIPTORS) {
    if (descriptor.workspace !== null && roles.includes(descriptor.role)) {
      return descriptor.workspace;
    }
  }
  return null;
}

/** Human-readable label for a role key (falls back to the key with spaces). */
export function roleLabel(role: string | null): string {
  if (role === null) {
    return 'No application role';
  }
  return ROLE_DESCRIPTORS.find((d) => d.role === role)?.label ?? role.replaceAll('_', ' ');
}
