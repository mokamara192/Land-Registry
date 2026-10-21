/**
 * The six PR1 roles. These strings are the Keycloak realm role names and the
 * values the API authorises against. Authorisation is enforced server-side;
 * client-side use of these values is for navigation and presentation only.
 */
export const ROLES = [
  'citizen',
  'surveyor',
  'land_officer',
  'district_admin',
  'national_admin',
] as const;

export type Role = (typeof ROLES)[number];

/** Human-readable labels for UI display. */
export const ROLE_LABELS: Record<Role, string> = {
  citizen: 'Citizen / Landowner',
  surveyor: 'Surveyor',
  land_officer: 'Land Officer',
  district_admin: 'District Administrator',
  national_admin: 'National Administrator',
};

export function isRole(value: string): value is Role {
  return (ROLES as readonly string[]).includes(value);
}
