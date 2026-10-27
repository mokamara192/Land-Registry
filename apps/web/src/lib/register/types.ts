/**
 * PR2-M2 rights-register API contracts (camelCase, as returned by /api/v1). Read-only
 * shapes; the portal never computes a right, a share total or a consent outcome.
 */

export interface Classification {
  readonly code: string;
  readonly label: string;
  readonly appliesToParcels: boolean;
  readonly appliesToGroups: boolean;
  readonly legalEffectNote: string;
  readonly isActive: boolean;
}

export interface RightType {
  readonly code: string;
  readonly label: string;
  readonly category: string;
  readonly holderRule: 'PARTY' | 'GROUP' | 'ANY' | 'OPTIONAL';
  readonly isRestriction: boolean;
  readonly allowsShare: boolean;
  readonly isPr1Mirror: boolean;
  readonly isPlaceholder: boolean;
  readonly registrable: boolean;
  readonly legalEffectNote: string;
}

export interface RegisterReference {
  readonly classifications: readonly Classification[];
  readonly rightTypes: readonly RightType[];
  readonly notice: string;
  readonly restrictionNotice: string;
}

export interface GroupSummary {
  readonly id: string;
  readonly groupRef: string;
  readonly name: string;
  readonly classificationCode: string;
  readonly districtCode: string;
  readonly communityCode: string | null;
  readonly status: 'ACTIVE' | 'INACTIVE';
  readonly activeMembers: number;
  readonly activeRepresentatives: number;
  readonly createdAt: string;
}

export interface GroupList {
  readonly items: readonly GroupSummary[];
  readonly page: number;
  readonly pageSize: number;
  readonly total: number;
  readonly notice: string;
}

export interface Party {
  readonly id: string;
  readonly personId: string;
  readonly displayName: string;
  readonly category: string;
  readonly startDate: string;
  readonly endDate: string | null;
  readonly status: string;
  readonly evidenceReference: string | null;
  readonly note: string | null;
  readonly createdBy: string;
  readonly createdAt: string;
  readonly endedAt: string | null;
  readonly endedBy: string | null;
  readonly endReason: string | null;
}

export interface ConsentRecord {
  readonly id: string;
  readonly subjectKind: string;
  readonly rightRef: string | null;
  readonly parcelRef: string | null;
  readonly subjectReference: string | null;
  readonly respondentKind: string;
  readonly respondentName: string;
  readonly response: string;
  readonly respondedOn: string;
  readonly evidenceReference: string | null;
  readonly note: string | null;
  readonly recordedBy: string;
  readonly recordedAt: string;
}

export interface HistoryEntry {
  readonly at: string;
  readonly effectiveOn: string | null;
  readonly kind: string;
  readonly subject: string;
  readonly actor: string;
  readonly reason: string | null;
}

export interface RestrictionFacts {
  readonly basis: string;
  readonly sourceAuthority: string;
  readonly sourceReference: string;
  readonly affectedRightId: string | null;
  readonly affectedRightRef: string | null;
  readonly expiresOn: string | null;
  readonly enforcement: string;
}

export interface LandRight {
  readonly id: string;
  readonly rightRef: string;
  readonly parcelId: string;
  readonly parcelRef: string;
  readonly rightTypeCode: string;
  readonly rightTypeLabel: string;
  readonly category: string;
  readonly isRestriction: boolean;
  readonly holderType: string | null;
  readonly holderId: string | null;
  readonly holderName: string | null;
  readonly holderRef: string | null;
  readonly status: string;
  readonly effectiveFrom: string;
  readonly effectiveTo: string | null;
  readonly shareNumerator: number | null;
  readonly shareDenominator: number | null;
  readonly pr1InterestType: string | null;
  readonly pr1OwnershipInterestId: string | null;
  readonly origin: string;
  readonly sourceInstrumentReference: string | null;
  readonly note: string | null;
  readonly createdBy: string;
  readonly createdAt: string;
  readonly endedAt: string | null;
  readonly endedBy: string | null;
  readonly endReason: string | null;
  readonly restriction: RestrictionFacts | null;
}

export interface RightEvent {
  readonly id: string;
  readonly landRightId: string;
  readonly eventType: string;
  readonly effectiveOn: string;
  readonly occurredAt: string;
  readonly recordedAt: string;
  readonly recordedBy: string;
  readonly origin: string;
  readonly reason: string | null;
}

export interface GroupDetail {
  readonly id: string;
  readonly groupRef: string;
  readonly name: string;
  readonly classificationCode: string;
  readonly districtId: string;
  readonly districtCode: string;
  readonly communityId: string | null;
  readonly communityCode: string | null;
  readonly status: 'ACTIVE' | 'INACTIVE';
  readonly evidenceReference: string | null;
  readonly evidenceNote: string | null;
  readonly createdBy: string;
  readonly createdAt: string;
  readonly members: readonly Party[];
  readonly representatives: readonly Party[];
  readonly consents: readonly ConsentRecord[];
  readonly heldRights: readonly LandRight[] | null;
  readonly history: readonly HistoryEntry[];
  readonly notice: string;
  readonly consentNotice: string;
}

export interface ParcelClassification {
  readonly id: string;
  readonly classificationCode: string;
  readonly label: string;
  readonly status: string;
  readonly basisNote: string;
  readonly createdBy: string;
  readonly createdAt: string;
  readonly endedAt: string | null;
  readonly endReason: string | null;
}

export interface ParcelRights {
  readonly parcelId: string;
  readonly parcelRef: string;
  readonly parcelStatus: string;
  readonly districtCode: string | null;
  readonly rights: readonly LandRight[] | null;
  readonly restrictions: readonly LandRight[] | null;
  readonly classifications: readonly ParcelClassification[] | null;
  readonly events: readonly RightEvent[];
  readonly notice: string;
  readonly restrictionNotice: string;
}

export interface ParcelLookup {
  readonly id: string;
  readonly parcelRef: string;
  readonly status: string;
  readonly districtCode: string | null;
}

export interface PersonOption {
  readonly id: string;
  readonly displayName: string;
}

export interface PersonSearch {
  readonly items: readonly PersonOption[];
}

export const MEMBER_CATEGORIES = ['MEMBER', 'HOUSEHOLD_HEAD', 'ELDER', 'OTHER'] as const;
export const REPRESENTATIVE_CATEGORIES = ['PRIMARY', 'ALTERNATE'] as const;
export const CONSENT_RESPONSES = ['ACKNOWLEDGED', 'CONSENTED', 'DECLINED'] as const;
export const CONSENT_SUBJECTS = ['LAND_RIGHT', 'PARCEL', 'GROUP_ADMINISTRATION', 'OTHER'] as const;
export const RESTRICTION_BASES = [
  'COURT',
  'ADMINISTRATIVE',
  'MORTGAGE_LIEN',
  'GOVERNMENT_NOTICE',
  'OTHER',
] as const;
export const HOLDER_TYPES = ['PERSON', 'INSTITUTION', 'LANDHOLDING_GROUP'] as const;

/** "1/2" or "—". Display only. */
export function shareText(r: LandRight): string {
  return r.shareNumerator === null || r.shareDenominator === null
    ? '—'
    : `${r.shareNumerator}/${r.shareDenominator}`;
}
