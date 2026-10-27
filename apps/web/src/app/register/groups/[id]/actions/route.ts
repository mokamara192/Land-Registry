import {
  back,
  field,
  forbiddenOrigin,
  isSameOrigin,
  isUuid,
  postDecision,
  requirePortalSession,
} from '@/lib/officer/actions';
import {
  CONSENT_RESPONSES,
  MEMBER_CATEGORIES,
  REPRESENTATIVE_CATEGORIES,
} from '@/lib/register/types';

const DATE = /^[0-9]{4}-[0-9]{2}-[0-9]{2}$/;

function dateField(form: FormData, name: string): string | null {
  const value = field(form, name);
  return value !== null && DATE.test(value) ? value : null;
}

function uuidField(form: FormData, name: string): string | null {
  const value = field(form, name);
  return value !== null && isUuid(value) ? value : null;
}

function oneOf<T extends string>(value: string | null, allowed: readonly T[]): T | null {
  return value !== null && (allowed as readonly string[]).includes(value) ? (value as T) : null;
}

/**
 * Landholding-group actions (PR2-M2): add / end members, appoint / replace / end
 * representatives, record consent evidence. Same-origin form POST -> exactly one API
 * call. The API enforces group:manage, the group's jurisdiction, the historised
 * end-never-edit rules, uniqueness and the audit trail; the portal forwards only the
 * fields of the API contract and redirects back with an outcome CODE.
 */
export async function POST(request: Request, context: { params: Promise<{ id: string }> }) {
  const { id } = await context.params;
  if (!isUuid(id)) {
    return new Response('Not found.', { status: 404 });
  }
  if (!isSameOrigin(request)) {
    return forbiddenOrigin();
  }
  const page = `/register/groups/${id}`;
  const signIn = await requirePortalSession(page);
  if (signIn !== null) {
    return signIn;
  }
  const form = await request.formData();
  const base = `/api/v1/landholding-groups/${id}`;
  const done = (outcome: { ok: true } | { ok: false; code: string }, okCode: string): Response =>
    back(page, outcome.ok ? { ok: okCode } : { error: outcome.code });

  switch (field(form, 'action')) {
    case 'ADD_MEMBER': {
      const personId = uuidField(form, 'personId');
      const category = oneOf(field(form, 'category'), MEMBER_CATEGORIES);
      const startDate = dateField(form, 'startDate');
      if (personId === null || category === null || startDate === null) {
        return back(page, { error: 'invalid_form' });
      }
      const outcome = await postDecision(
        `${base}/members`,
        { personId, category, startDate, evidenceReference: field(form, 'evidenceReference') },
        null,
      );
      return done(outcome, 'member_added');
    }
    case 'END_MEMBER':
    case 'END_REPRESENTATIVE': {
      const partyId = uuidField(form, 'partyId');
      const endDate = dateField(form, 'endDate');
      const reason = field(form, 'reason');
      if (partyId === null || endDate === null || reason === null) {
        return back(page, { error: 'invalid_form' });
      }
      const member = field(form, 'action') === 'END_MEMBER';
      const outcome = await postDecision(
        `${base}/${member ? 'members' : 'representatives'}/${partyId}/end`,
        { endDate, reason },
        null,
      );
      return done(outcome, member ? 'member_ended' : 'representative_ended');
    }
    case 'APPOINT_REPRESENTATIVE': {
      const personId = uuidField(form, 'personId');
      const category = oneOf(field(form, 'category'), REPRESENTATIVE_CATEGORIES);
      const startDate = dateField(form, 'startDate');
      const replaces = uuidField(form, 'replacesRepresentativeId');
      const replacementReason = field(form, 'replacementReason');
      if (personId === null || category === null || startDate === null) {
        return back(page, { error: 'invalid_form' });
      }
      if (replaces !== null && replacementReason === null) {
        return back(page, { error: 'reason_required' });
      }
      const outcome = await postDecision(
        `${base}/representatives`,
        {
          personId,
          category,
          startDate,
          evidenceReference: field(form, 'evidenceReference'),
          replacesRepresentativeId: replaces,
          replacementReason: replaces !== null ? replacementReason : null,
        },
        null,
      );
      return done(outcome, replaces !== null ? 'representative_replaced' : 'representative_appointed');
    }
    case 'RECORD_CONSENT': {
      const respondent = field(form, 'respondent');
      const match = respondent === null ? null : /^(MEMBER|REPRESENTATIVE):(.+)$/.exec(respondent);
      const response = oneOf(field(form, 'response'), CONSENT_RESPONSES);
      const respondedOn = dateField(form, 'respondedOn');
      if (match === null || !isUuid(match[2] ?? '') || response === null || respondedOn === null) {
        return back(page, { error: 'invalid_form' });
      }
      const kind = match[1] as 'MEMBER' | 'REPRESENTATIVE';
      const outcome = await postDecision(
        `${base}/consent-records`,
        {
          subjectKind: 'OTHER',
          subjectReference: field(form, 'subjectReference'),
          respondentKind: kind,
          memberId: kind === 'MEMBER' ? match[2] : null,
          representativeId: kind === 'REPRESENTATIVE' ? match[2] : null,
          response,
          respondedOn,
          evidenceReference: field(form, 'evidenceReference'),
        },
        null,
      );
      return done(outcome, 'consent_recorded');
    }
    default:
      return back(page, { error: 'invalid_form' });
  }
}
