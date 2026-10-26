/**
 * The six application roles (PR2-M1, ADR-0018). These strings are the Keycloak
 * realm role names. A role is never sufficient for access on its own: the API
 * derives permissions from the role baseline, the user's active memberships and
 * jurisdiction scopes, and individual grants, and enforces them server-side.
 * Client-side use of these values is for navigation and presentation only.
 * Public access is the absence of authentication, not a role.
 */
export const ROLES = [
  'citizen',
  'surveyor',
  'land_officer',
  'district_admin',
  'legal_finance_compliance',
  'national_admin',
] as const;

export type Role = (typeof ROLES)[number];

/** Human-readable labels for UI display. */
export const ROLE_LABELS: Record<Role, string> = {
  citizen: 'Citizen / Landowner',
  surveyor: 'Surveyor',
  land_officer: 'Land Officer',
  district_admin: 'District Administrator',
  legal_finance_compliance: 'Legal, Finance and Compliance',
  national_admin: 'National Administrator',
};

/** Roles whose work happens in the web portal rather than the mobile app. */
export const WEB_PORTAL_ROLES: readonly Role[] = [
  'land_officer',
  'district_admin',
  'legal_finance_compliance',
  'national_admin',
];

export function isRole(value: string): value is Role {
  return (ROLES as readonly string[]).includes(value);
}
