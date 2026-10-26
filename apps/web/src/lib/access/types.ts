/** Response contracts of the PR2-M1 access-administration and compliance API. */

export type AccountStatus = 'ACTIVE' | 'DISABLED';

export const ROLE_NAMES = [
  'citizen',
  'surveyor',
  'land_officer',
  'district_admin',
  'legal_finance_compliance',
  'national_admin',
] as const;
export type RoleName = (typeof ROLE_NAMES)[number];

export const MEMBERSHIP_ROLES = [
  'surveyor',
  'land_officer',
  'district_admin',
  'legal_finance_compliance',
  'national_admin',
] as const;

export const SCOPE_LEVELS = ['NATIONAL', 'DISTRICT', 'ADMIN_AREA', 'COMMUNITY'] as const;
export type ScopeLevel = (typeof SCOPE_LEVELS)[number];

export interface Organization {
  readonly id: string;
  readonly code: string;
  readonly name: string;
  readonly organizationType: string;
  readonly districtCode: string | null;
  readonly isActive: boolean;
}

export interface OrganizationList {
  readonly items: readonly Organization[];
  readonly notice: string;
}

export interface DirectoryItem {
  readonly id: string;
  readonly username: string;
  readonly displayName: string | null;
  readonly accountStatus: AccountStatus;
  readonly lastSeenAt: string | null;
  readonly membershipRoles: readonly string[];
  readonly organizations: readonly string[];
}

export interface Directory {
  readonly items: readonly DirectoryItem[];
  readonly page: number;
  readonly pageSize: number;
  readonly total: number;
  readonly notice: string;
}

export interface Scope {
  readonly id: string;
  readonly level: ScopeLevel;
  readonly districtCode: string | null;
  readonly administrativeAreaCode: string | null;
  readonly communityCode: string | null;
  readonly status: string;
  readonly reason: string;
  readonly createdBySubject: string;
  readonly createdAt: string;
  readonly revokedAt: string | null;
  readonly revokeReason: string | null;
}

export interface Grant {
  readonly id: string;
  readonly permission: string;
  readonly status: string;
  readonly reason: string;
  readonly grantedBySubject: string;
  readonly grantedAt: string;
  readonly revokedAt: string | null;
  readonly revokeReason: string | null;
  readonly effective: boolean;
}

export interface Membership {
  readonly id: string;
  readonly organizationId: string;
  readonly organizationCode: string;
  readonly organizationName: string;
  readonly organizationType: string;
  readonly districtCode: string | null;
  readonly role: string;
  readonly status: string;
  readonly reason: string;
  readonly createdBySubject: string;
  readonly createdAt: string;
  readonly endedAt: string | null;
  readonly endReason: string | null;
  readonly scopes: readonly Scope[];
  readonly grants: readonly Grant[];
  readonly baselinePermissions: readonly string[];
  readonly grantablePermissions: readonly string[];
}

export type AdminAction =
  | 'ENABLE_ACCOUNT'
  | 'DISABLE_ACCOUNT'
  | 'ASSIGN_ROLE'
  | 'REMOVE_ROLE'
  | 'ADD_MEMBERSHIP'
  | 'END_MEMBERSHIP'
  | 'ADD_SCOPE'
  | 'REVOKE_SCOPE'
  | 'GRANT_PERMISSION'
  | 'REVOKE_GRANT';

export interface AccountDetail {
  readonly id: string;
  readonly keycloakSubject: string;
  readonly username: string;
  readonly displayName: string | null;
  readonly accountStatus: AccountStatus;
  readonly statusChangedAt: string | null;
  readonly statusReason: string | null;
  readonly firstSeenAt: string | null;
  readonly lastSeenAt: string | null;
  readonly version: number;
  readonly keycloakAvailable: boolean;
  readonly keycloakEnabled: boolean | null;
  readonly realmRoles: readonly string[];
  readonly memberships: readonly Membership[];
  readonly allowedActions: readonly string[];
  readonly notice: string;
}

export interface GeographyDistrict {
  readonly id: string;
  readonly code: string;
  readonly name: string;
}

export interface GeographyArea {
  readonly id: string;
  readonly code: string;
  readonly name: string;
  readonly area_type: string;
  readonly district_code: string;
}

export interface GeographyCommunity {
  readonly id: string;
  readonly code: string;
  readonly name: string;
  readonly district_code: string;
  readonly area_code: string | null;
}

export interface ReferenceGeography {
  readonly districts: readonly GeographyDistrict[];
  readonly areas: readonly GeographyArea[];
  readonly communities: readonly GeographyCommunity[];
}

export interface AuditEvent {
  readonly id: string;
  readonly occurredAt: string;
  readonly correlationId: string | null;
  readonly actorSubject: string;
  readonly actorRoles: readonly string[];
  readonly actorPermission: string | null;
  readonly action: string;
  readonly outcome: string;
  readonly resourceType: string;
  readonly resourceId: string | null;
  readonly applicationId: string | null;
  readonly districtCode: string | null;
  readonly previousState: Record<string, unknown> | null;
  readonly newState: Record<string, unknown> | null;
  readonly details: Record<string, unknown>;
}

export interface AuditSearch {
  readonly items: readonly AuditEvent[];
  readonly page: number;
  readonly pageSize: number;
  readonly total: number;
  readonly notice: string;
}

export interface CountItem {
  readonly districtCode: string | null;
  readonly status: string;
  readonly count: number;
}

export interface RegistrySummary {
  readonly applications: readonly CountItem[];
  readonly parcels: readonly CountItem[];
  readonly transfers: readonly CountItem[];
  readonly certificates: readonly CountItem[];
  readonly notice: string;
}
