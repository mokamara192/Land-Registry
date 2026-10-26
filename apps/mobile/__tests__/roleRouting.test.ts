import { WEB_PORTAL_ROLES, routeFor } from '../src/navigation/roleRouting';

describe('mobile role routing (PR2-M1, six roles)', () => {
  it('sends citizens and surveyors to their mobile experience', () => {
    expect(routeFor({ primaryRole: 'citizen', accountStatus: 'ACTIVE' })).toBe('citizen');
    expect(routeFor({ primaryRole: 'surveyor', accountStatus: 'ACTIVE' })).toBe('surveyor');
  });

  it('sends every staff role, including legal_finance_compliance, to the web-portal notice', () => {
    for (const role of [
      'land_officer',
      'district_admin',
      'legal_finance_compliance',
      'national_admin',
    ]) {
      expect(routeFor({ primaryRole: role, accountStatus: 'ACTIVE' })).toBe('web_portal_role');
    }
    expect(WEB_PORTAL_ROLES).toHaveLength(4);
  });

  it('refuses a disabled account whatever its role', () => {
    for (const role of ['citizen', 'surveyor', 'national_admin', null]) {
      expect(routeFor({ primaryRole: role, accountStatus: 'DISABLED' })).toBe('account_disabled');
    }
  });

  it('fails closed for no role or an unknown role', () => {
    expect(routeFor({ primaryRole: null, accountStatus: 'ACTIVE' })).toBe('no_role');
    expect(routeFor({ primaryRole: 'public', accountStatus: 'ACTIVE' })).toBe('no_role');
    expect(routeFor({ primaryRole: 'superuser' })).toBe('no_role');
  });

  it('treats a response without accountStatus (pre-PR2 API) as active', () => {
    expect(routeFor({ primaryRole: 'citizen' })).toBe('citizen');
  });
});
