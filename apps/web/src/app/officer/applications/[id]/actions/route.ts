import {
  back,
  field,
  forbiddenOrigin,
  idempotencyKey,
  intField,
  isSameOrigin,
  isUuid,
  postDecision,
  requirePortalSession,
} from '@/lib/officer/actions';
import { INITIAL_INTEREST_TYPES } from '@/lib/officer/types';

const CAPTURE_METHODS = ['GNSS_HANDHELD', 'GNSS_RTK', 'TOTAL_STATION', 'DIGITISED'];

/**
 * Application-level officer decisions (PR1-M6): start review, assign survey,
 * approve registration, reject registration.
 *
 * This handler only translates a same-origin form POST into one API call. It
 * never decides whether the action is allowed; the API does, every time.
 */
export async function POST(request: Request, context: { params: Promise<{ id: string }> }) {
  const { id } = await context.params;
  if (!isUuid(id)) {
    return new Response('Not found.', { status: 404 });
  }
  if (!isSameOrigin(request)) {
    return forbiddenOrigin();
  }
  const page = `/officer/applications/${id}`;
  const signIn = await requirePortalSession(page);
  if (signIn !== null) {
    return signIn;
  }

  const form = await request.formData();
  const action = field(form, 'action');
  const expectedVersion = intField(form, 'expectedVersion');
  if (expectedVersion === null) {
    return back(page, { error: 'invalid_form' });
  }

  switch (action) {
    case 'START_REVIEW': {
      const outcome = await postDecision(
        `/api/v1/officer/applications/${id}/start-review`,
        { expectedVersion },
        null,
      );
      return back(page, outcome.ok ? { ok: 'review_started' } : { error: outcome.code });
    }
    case 'ASSIGN_SURVEY': {
      const surveyor = field(form, 'assignedSurveyorSubject');
      const method = field(form, 'captureMethod');
      const clientSurveyUuid = field(form, 'clientSurveyUuid');
      if (
        surveyor === null ||
        surveyor.length > 64 ||
        method === null ||
        !CAPTURE_METHODS.includes(method) ||
        clientSurveyUuid === null ||
        !isUuid(clientSurveyUuid)
      ) {
        return back(page, { error: 'invalid_form' });
      }
      const outcome = await postDecision(
        '/api/v1/surveys',
        {
          registrationApplicationId: id,
          surveyPurpose: 'NEW_REGISTRATION',
          assignedSurveyorSubject: surveyor,
          captureMethod: method,
          notes: field(form, 'notes'),
          clientSurveyUuid,
          expectedApplicationVersion: expectedVersion,
        },
        null,
      );
      return back(page, outcome.ok ? { ok: 'survey_assigned' } : { error: outcome.code });
    }
    case 'APPROVE_REGISTRATION': {
      const interestType = field(form, 'interestType');
      if (
        interestType === null ||
        !(INITIAL_INTEREST_TYPES as readonly string[]).includes(interestType)
      ) {
        return back(page, { error: 'invalid_form' });
      }
      const outcome = await postDecision(
        `/api/v1/officer/applications/${id}/approve-registration`,
        {
          expectedVersion,
          interestType,
          approvalNote: field(form, 'approvalNote'),
          internalNote: field(form, 'internalNote'),
        },
        idempotencyKey(form),
      );
      return back(page, outcome.ok ? { ok: 'registration_approved' } : { error: outcome.code });
    }
    case 'REJECT_REGISTRATION': {
      const outcome = await postDecision(
        `/api/v1/officer/applications/${id}/reject-registration`,
        {
          expectedVersion,
          reason: field(form, 'reason'),
          internalNote: field(form, 'internalNote'),
        },
        idempotencyKey(form),
      );
      return back(page, outcome.ok ? { ok: 'registration_rejected' } : { error: outcome.code });
    }
    default:
      return back(page, { error: 'invalid_form' });
  }
}
