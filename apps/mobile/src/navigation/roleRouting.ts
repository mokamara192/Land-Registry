/**
 * Mobile role routing (PR2-M1, ADR-0011, ADR-0018). Pure, so it is unit-tested and
 * identical on Android and iOS.
 *
 * Decides only which home experience the app shows. It grants nothing: the role and
 * account status come from `/api/v1/me`, and every data call is authorised again by
 * the API with the caller's permissions and jurisdiction.
 *
 * The role lists mirror `packages/shared-types/src/roles.ts` (six roles).
 */

export type MobileRoute =
  | 'citizen'
  | 'surveyor'
  | 'web_portal_role'
  | 'account_disabled'
  | 'no_role';

/** Staff roles whose work is a web-portal experience by design (PR1-M0 §5). */
export const WEB_PORTAL_ROLES: readonly string[] = [
  'land_officer',
  'district_admin',
  'legal_finance_compliance',
  'national_admin',
];

export interface RoutablePrincipal {
  readonly primaryRole: string | null;
  /** Registry account status (PR2-M1). Absent from a pre-PR2 API: treated as active. */
  readonly accountStatus?: string;
}

export function routeFor(principal: RoutablePrincipal): MobileRoute {
  if (principal.accountStatus === 'DISABLED') {
    return 'account_disabled';
  }
  const role = principal.primaryRole;
  if (role === 'citizen') {
    return 'citizen';
  }
  if (role === 'surveyor') {
    return 'surveyor';
  }
  if (role !== null && WEB_PORTAL_ROLES.includes(role)) {
    return 'web_portal_role';
  }
  return 'no_role';
}
