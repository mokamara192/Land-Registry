/**
 * Permission-based page access and navigation for the portal (PR2-M1, ADR-0018).
 *
 * The portal never decides access from a role name. Each protected page names the
 * permissions that admit it, and they are the SAME permissions the API guard of the
 * page's primary data call requires, so the page guard and the API agree. The
 * permissions come from the API (`/api/v1/me`) on every request, not from the
 * sign-in snapshot, so a grant, revocation or account disablement applies to the
 * next page load.
 *
 * Presentation only: a page guard bypassed by a crafted request still meets the API,
 * which re-checks the permission AND the jurisdiction of every record.
 *
 * Pure module (no server imports), so it can be checked by scripts and tests.
 */

/** Permission codes the portal refers to (the PR1 `resource:action` syntax). */
export const P = {
  applicationReview: 'application:review',
  surveyReview: 'survey:review',
  ownershipRegister: 'ownership:register',
  certificateView: 'certificate:view',
  transferReview: 'transfer:review',
  recordViewNational: 'record:view_national',
  blockchainStatusView: 'blockchain:status_view',
  userView: 'user:view',
  userManage: 'user:manage',
  roleManage: 'role:manage',
  membershipManage: 'membership:manage',
  grantManage: 'grant:manage',
  organizationView: 'organization:view',
  auditRead: 'audit:read',
  auditViewDistrict: 'audit:view_district',
  auditViewNational: 'audit:view_national',
  reportRead: 'report:read',
  districtReportView: 'district:report_view',
  reportViewNational: 'report:view_national',
  complianceReview: 'compliance:review',
  // PR2-M2 landholding groups and the rights register
  groupView: 'group:view',
  groupManage: 'group:manage',
  rightView: 'right:view',
  rightRegister: 'right:register',
  rightEnd: 'right:end',
  restrictionView: 'restriction:view',
  restrictionApply: 'restriction:apply',
  restrictionManage: 'restriction:manage',
  // PR2-M3 technical QA, resurvey cases, boundary-correction proposals, GIS workspace
  surveyQaReview: 'survey:qa_review',
  surveyQaReturn: 'survey:qa_return',
  surveyCertify: 'survey:certify',
  surveyAssign: 'survey:assign',
  parcelRegister: 'parcel:register',
  districtMapView: 'district:map_view',
  correctionRequest: 'correction:request',
  correctionReview: 'correction:review',
  gisExport: 'gis:export',
} as const;

/** Mirrors `app.services.resurvey.CASE_READ_PERMISSIONS`. */
export const RESURVEY_READ_PERMISSIONS: readonly string[] = [
  P.surveyAssign,
  P.surveyReview,
  P.correctionRequest,
  P.correctionReview,
];

/** Mirrors `app.services.boundary_corrections.PROPOSAL_READ_PERMISSIONS`. */
export const PROPOSAL_READ_PERMISSIONS: readonly string[] = [
  P.correctionRequest,
  P.correctionReview,
];

/** Mirrors `app.services.cadastre.PARCEL_READ_CAPABILITIES` (GIS workspace guard). */
export const PARCEL_READ_PERMISSIONS: readonly string[] = [
  P.parcelRegister,
  P.surveyReview,
  P.districtMapView,
  P.recordViewNational,
];

/** Mirrors the API guard of GET /api/v1/parcels/{id}/land-rights. */
export const REGISTER_READ_PERMISSIONS: readonly string[] = [P.rightView, P.restrictionView];

/** Mirrors `app.services.compliance.AUDIT_PERMISSIONS`. */
export const AUDIT_PERMISSIONS: readonly string[] = [
  P.auditRead,
  P.auditViewDistrict,
  P.auditViewNational,
];

/** Mirrors `app.services.compliance.REPORT_PERMISSIONS`. */
export const REPORT_PERMISSIONS: readonly string[] = [
  P.reportRead,
  P.districtReportView,
  P.reportViewNational,
];

/**
 * The legal / finance / compliance modular permissions (grant-only, ADR-0018). Only
 * audit search and the registry summary exist in PR2-M1; the others are recorded so
 * the overview can say which are held and that their workflows are not built yet.
 */
export const COMPLIANCE_MODULE_PERMISSIONS: readonly string[] = [
  'audit:read',
  'report:read',
  'compliance:review',
  'investigation:export',
  'dispute:read',
  'dispute:manage',
  'restriction:manage',
  'objection:review',
  'valuation:manage',
  'fee:assess',
  'payment:verify',
  'receipt:manage',
];

/**
 * Page → any-of permissions. Each list equals the API guard of the page's primary
 * data call (named in the comment), which `infrastructure/scripts/web_m1_access_checks.py`
 * exercises from both sides.
 */
export const PAGE_PERMISSIONS = {
  /** GET /api/v1/officer/review-queue (REVIEW_QUEUE_VIEWED) */
  officerOverview: [P.applicationReview],
  officerQueue: [P.applicationReview],
  /** GET /api/v1/officer/applications/{id} */
  officerApplication: [P.applicationReview],
  /** GET /api/v1/officer/surveys/{id} (survey:review only; not district_admin) */
  officerSurvey: [P.surveyReview],
  /** GET /api/v1/parcels/{id}/ownership */
  officerParcel: [P.ownershipRegister, P.recordViewNational],
  /** GET /api/v1/certificates/{id} */
  officerCertificate: [P.certificateView],
  /** GET /api/v1/officer/transfers and /officer/transfers/{id} */
  officerTransfers: [P.transferReview, P.recordViewNational],
  /** GET /api/v1/blockchain/status (national scope) */
  adminOverview: [P.recordViewNational],
  adminBlockchain: [P.recordViewNational],
  /** GET /api/v1/admin/users, /admin/users/{id} */
  accessUsers: [P.userView],
  /** GET /api/v1/admin/organizations */
  accessOrganizations: [P.organizationView],
  /** Compliance overview: any audit, report or modular compliance permission. */
  complianceOverview: [
    ...new Set([...AUDIT_PERMISSIONS, ...REPORT_PERMISSIONS, ...COMPLIANCE_MODULE_PERMISSIONS]),
  ],
  /** GET /api/v1/compliance/audit-events */
  complianceAudit: AUDIT_PERMISSIONS,
  /** GET /api/v1/compliance/registry-summary */
  complianceReports: REPORT_PERMISSIONS,
  /** PR2-M2 register overview: any group or register read permission. */
  registerOverview: [P.groupView, ...REGISTER_READ_PERMISSIONS],
  /** GET /api/v1/landholding-groups, /landholding-groups/{id} */
  registerGroups: [P.groupView],
  /** GET /api/v1/parcels/{id}/land-rights, /land-register/parcels */
  registerParcelRights: REGISTER_READ_PERMISSIONS,
  /** GET /api/v1/survey-qa/queue and /survey-qa/legacy-exceptions (SURVEY_QA_QUEUE_VIEWED) */
  surveyQa: [P.surveyQaReview],
  /** GET /api/v1/survey-qa/surveys/{id} (SURVEY_QA_OPENED) */
  surveyQaDetail: [P.surveyQaReview, P.surveyQaReturn],
  /** GET /api/v1/resurvey-cases, /resurvey-cases/{id} */
  resurveyCases: RESURVEY_READ_PERMISSIONS,
  /** GET /api/v1/boundary-corrections, /boundary-corrections/{id} */
  boundaryProposals: PROPOSAL_READ_PERMISSIONS,
  /** GET /api/v1/parcels/{id}/gis-workspace and /status-history */
  parcelGis: PARCEL_READ_PERMISSIONS,
} as const satisfies Record<string, readonly string[]>;

export type PageKey = keyof typeof PAGE_PERMISSIONS;

export function holdsAny(held: readonly string[], required: readonly string[]): boolean {
  return required.some((permission) => held.includes(permission));
}

export function mayOpen(held: readonly string[], page: PageKey): boolean {
  return holdsAny(held, PAGE_PERMISSIONS[page]);
}

export type Workspace =
  | '/admin'
  | '/officer'
  | '/compliance'
  | '/access/users'
  | '/register'
  | '/survey-qa'
  | '/officer/resurvey-cases';

/**
 * Where /portal sends a signed-in user: the broadest workspace their CURRENT
 * permissions open, or null (no staff permission, e.g. a staff role without an
 * active membership, a citizen, a surveyor or a disabled account).
 */
export function workspaceForPermissions(held: readonly string[]): Workspace | null {
  if (mayOpen(held, 'adminOverview')) {
    return '/admin';
  }
  if (mayOpen(held, 'officerOverview')) {
    return '/officer';
  }
  if (mayOpen(held, 'complianceOverview')) {
    return '/compliance';
  }
  if (mayOpen(held, 'accessUsers')) {
    return '/access/users';
  }
  if (mayOpen(held, 'registerOverview')) {
    return '/register';
  }
  // PR2-M3: a QA surveyor (QA grants through an active surveyor membership).
  if (mayOpen(held, 'surveyQa')) {
    return '/survey-qa';
  }
  if (mayOpen(held, 'resurveyCases')) {
    return '/officer/resurvey-cases';
  }
  return null;
}

export interface NavItem {
  readonly href: string;
  readonly label: string;
  readonly icon:
    | 'officer'
    | 'review'
    | 'transfer'
    | 'national'
    | 'ledger'
    | 'key'
    | 'district'
    | 'shield'
    | 'eye'
    | 'database'
    | 'certificate'
    | 'survey';
  readonly matches?: readonly string[];
}

export interface NavGroup {
  readonly label: string;
  readonly items: readonly NavItem[];
}

/** Side navigation built from the caller's current permissions. Grants nothing. */
export function navGroupsFor(held: readonly string[]): NavGroup[] {
  const groups: NavGroup[] = [];

  const national: NavItem[] = [];
  if (mayOpen(held, 'adminOverview')) {
    national.push({ href: '/admin', label: 'Overview', icon: 'national' });
  }
  if (mayOpen(held, 'adminBlockchain')) {
    national.push({
      href: '/admin/blockchain',
      label: 'Ledger anchoring',
      icon: 'ledger',
      matches: ['/admin/blockchain/'],
    });
  }
  if (national.length > 0) {
    groups.push({ label: 'National administration', items: national });
  }

  const registry: NavItem[] = [];
  if (mayOpen(held, 'officerOverview')) {
    registry.push({ href: '/officer', label: 'Overview', icon: 'officer' });
    registry.push({
      href: '/officer/queue',
      label: 'Review queue',
      icon: 'review',
      matches: [
        '/officer/applications/',
        '/officer/surveys/',
        '/officer/parcels/',
        '/officer/certificates/',
      ],
    });
  }
  if (mayOpen(held, 'officerTransfers')) {
    registry.push({
      href: '/officer/transfers',
      label: 'Ownership transfers',
      icon: 'transfer',
      matches: ['/officer/transfers/'],
    });
  }
  if (registry.length > 0) {
    groups.push({ label: 'Registry work', items: registry });
  }

  // PR2-M3 cadastral quality: technical QA, resurvey cases, boundary proposals.
  const cadastre: NavItem[] = [];
  if (mayOpen(held, 'surveyQa')) {
    cadastre.push({
      href: '/survey-qa',
      label: 'Survey QA',
      icon: 'survey',
      matches: ['/survey-qa/'],
    });
  }
  if (mayOpen(held, 'resurveyCases')) {
    cadastre.push({
      href: '/officer/resurvey-cases',
      label: 'Resurvey cases',
      icon: 'review',
      matches: ['/officer/resurvey-cases/'],
    });
  }
  if (mayOpen(held, 'boundaryProposals')) {
    cadastre.push({
      href: '/officer/boundary-proposals',
      label: 'Boundary proposals',
      icon: 'district',
      matches: ['/officer/boundary-proposals/'],
    });
  }
  if (cadastre.length > 0) {
    groups.push({ label: 'Cadastral quality', items: cadastre });
  }

  const register: NavItem[] = [];
  if (mayOpen(held, 'registerOverview')) {
    register.push({
      href: '/register',
      label: 'Rights register',
      icon: 'database',
      matches: ['/register/parcels/'],
    });
  }
  if (mayOpen(held, 'registerGroups')) {
    register.push({
      href: '/register/groups',
      label: 'Landholding groups',
      icon: 'district',
      matches: ['/register/groups/'],
    });
  }
  if (register.length > 0) {
    groups.push({ label: 'Groups and rights', items: register });
  }

  const access: NavItem[] = [];
  if (mayOpen(held, 'accessUsers')) {
    access.push({
      href: '/access/users',
      label: 'Users and memberships',
      icon: 'key',
      matches: ['/access/users/'],
    });
  }
  if (mayOpen(held, 'accessOrganizations') && mayOpen(held, 'accessUsers')) {
    access.push({ href: '/access/organizations', label: 'Organizations', icon: 'district' });
  }
  if (access.length > 0) {
    groups.push({ label: 'Access administration', items: access });
  }

  const compliance: NavItem[] = [];
  if (mayOpen(held, 'complianceOverview')) {
    compliance.push({ href: '/compliance', label: 'Overview', icon: 'shield' });
  }
  if (mayOpen(held, 'complianceAudit')) {
    compliance.push({ href: '/compliance/audit', label: 'Audit trail', icon: 'eye' });
  }
  if (mayOpen(held, 'complianceReports')) {
    compliance.push({ href: '/compliance/reports', label: 'Registry summary', icon: 'database' });
  }
  if (compliance.length > 0) {
    groups.push({ label: 'Compliance', items: compliance });
  }

  return groups;
}
