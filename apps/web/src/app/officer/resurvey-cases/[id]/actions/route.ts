import { NextResponse } from 'next/server';

import { authenticatedFetch } from '@/lib/auth/apiClient';
import { publicBaseUrl } from '@/lib/auth/oidc';
import { postEvidence, supersedeEvidence } from '@/lib/cadastre/evidence';
import { CAPTURE_METHODS } from '@/lib/cadastre/types';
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

const DECISIONS: Record<string, { path: string; ok: string }> = {
  ACCEPT_SURVEY: { path: 'accept', ok: 'resurvey_accepted' },
  REQUEST_CORRECTION: { path: 'request-correction', ok: 'resurvey_correction_requested' },
  REJECT_SURVEY: { path: 'reject', ok: 'resurvey_rejected' },
};
const CASE_CODES: Record<string, string> = { parcel_not_registered: 'case_parcel_not_registered' };

/**
 * Resurvey-case actions (PR2-M3): assign a resurvey, registry decisions on a case survey,
 * close, create a boundary-correction PROPOSAL, record and supersede case evidence.
 * Same-origin form POST -> exactly one API call. The API enforces every permission,
 * jurisdiction, separation-of-duties, state, version and idempotency rule; this handler
 * checks only CSRF and the form shape, and redirects back with an outcome CODE.
 */
export async function POST(request: Request, context: { params: Promise<{ id: string }> }) {
  const { id } = await context.params;
  if (!isUuid(id)) {
    return new Response('Not found.', { status: 404 });
  }
  if (!isSameOrigin(request)) {
    return forbiddenOrigin();
  }
  const page = `/officer/resurvey-cases/${id}`;
  const signIn = await requirePortalSession(page);
  if (signIn !== null) {
    return signIn;
  }
  const form = await request.formData();
  const base = `/api/v1/resurvey-cases/${id}`;
  const action = field(form, 'action') ?? '';
  const done = (outcome: { ok: true } | { ok: false; code: string }, okCode: string) =>
    back(page, outcome.ok ? { ok: okCode } : { error: CASE_CODES[outcome.code] ?? outcome.code });

  if (action === 'ASSIGN_SURVEY') {
    const expectedCaseVersion = intField(form, 'expectedCaseVersion');
    const surveyor = field(form, 'assignedSurveyorSubject');
    const method = field(form, 'captureMethod');
    const accuracyRaw = field(form, 'horizontalAccuracyTargetM');
    const accuracy = accuracyRaw === null ? null : Number.parseFloat(accuracyRaw);
    if (
      expectedCaseVersion === null ||
      surveyor === null ||
      surveyor.length > 64 ||
      method === null ||
      !(CAPTURE_METHODS as readonly string[]).includes(method) ||
      (accuracy !== null && !(Number.isFinite(accuracy) && accuracy > 0 && accuracy <= 1000))
    ) {
      return back(page, { error: 'invalid_form' });
    }
    const outcome = await postDecision(
      `${base}/surveys`,
      {
        expectedCaseVersion,
        assignedSurveyorSubject: surveyor,
        captureMethod: method,
        horizontalAccuracyTargetM: accuracy,
        instructions: field(form, 'instructions'),
      },
      null,
    );
    return done(outcome, 'resurvey_survey_assigned');
  }

  const decision = DECISIONS[action];
  if (decision !== undefined) {
    const surveyId = field(form, 'surveyId');
    const expectedCaseVersion = intField(form, 'expectedCaseVersion');
    const expectedSurveyVersion = intField(form, 'expectedSurveyVersion');
    if (
      surveyId === null ||
      !isUuid(surveyId) ||
      expectedCaseVersion === null ||
      expectedSurveyVersion === null
    ) {
      return back(page, { error: 'invalid_form' });
    }
    if (action !== 'ACCEPT_SURVEY' && field(form, 'reason') === null) {
      return back(page, { error: 'reason_required' });
    }
    const outcome = await postDecision(
      `${base}/surveys/${surveyId}/${decision.path}`,
      {
        expectedCaseVersion,
        expectedSurveyVersion,
        reason: field(form, 'reason'),
        internalNote: field(form, 'internalNote'),
      },
      idempotencyKey(form),
    );
    return done(outcome, decision.ok);
  }

  switch (action) {
    case 'CLOSE_CASE': {
      const expectedVersion = intField(form, 'expectedVersion');
      const reason = field(form, 'reason');
      if (expectedVersion === null || reason === null) {
        return back(page, { error: reason === null ? 'reason_required' : 'invalid_form' });
      }
      const outcome = await postDecision(`${base}/close`, { expectedVersion, reason }, null);
      return done(outcome, 'resurvey_case_closed');
    }
    case 'CREATE_PROPOSAL': {
      const reason = field(form, 'reason');
      const key = idempotencyKey(form);
      if (reason === null || key === null) {
        return back(page, { error: reason === null ? 'reason_required' : 'invalid_form' });
      }
      const result = await authenticatedFetch<{ proposal: { id: string } }>(
        `${base}/boundary-proposals`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', 'Idempotency-Key': key },
          body: JSON.stringify({ reason }),
        },
      );
      if (!result.ok || result.data === null) {
        const code =
          result.status === 401 ? 'not_signed_in' : (result.code ?? `http_${result.status}`);
        return back(page, { error: CASE_CODES[code] ?? code });
      }
      const url = new URL(
        `/officer/boundary-proposals/${result.data.proposal.id}`,
        publicBaseUrl(),
      );
      url.searchParams.set('result', 'proposal_created');
      return NextResponse.redirect(url, 303);
    }
    case 'ADD_EVIDENCE':
      return done(await postEvidence(`${base}/field-evidence`, form), 'evidence_recorded');
    case 'SUPERSEDE_EVIDENCE':
      return done(await supersedeEvidence(form), 'evidence_superseded');
    default:
      return back(page, { error: 'invalid_form' });
  }
}
