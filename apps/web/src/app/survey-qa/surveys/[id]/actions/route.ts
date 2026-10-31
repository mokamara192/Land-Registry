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

/** Form action -> API path, request body extras and success outcome code. */
const ACTIONS: Record<
  string,
  { path: string; ok: string; body: (form: FormData) => Record<string, unknown> }
> = {
  START_QA: { path: 'start', ok: 'qa_started', body: () => ({}) },
  APPROVE_QA: {
    path: 'approve',
    ok: 'qa_approved',
    body: (form) => ({ certify: false, comment: field(form, 'comment') }),
  },
  APPROVE_AND_CERTIFY: {
    path: 'approve',
    ok: 'qa_certified',
    body: (form) => ({ certify: true, comment: field(form, 'comment') }),
  },
  RETURN_QA: {
    path: 'return',
    ok: 'qa_returned',
    body: (form) => ({ reason: field(form, 'reason') ?? '', comment: field(form, 'comment') }),
  },
  LEGACY_APPROVE: {
    path: 'legacy-review',
    ok: 'legacy_qa_approved',
    body: (form) => ({ decision: 'APPROVED', comment: field(form, 'comment') }),
  },
  LEGACY_NOT_APPROVE: {
    path: 'legacy-review',
    ok: 'legacy_qa_not_approved',
    body: (form) => ({
      decision: 'NOT_APPROVED',
      reason: field(form, 'reason'),
      comment: field(form, 'comment'),
    }),
  },
};

/**
 * Technical QA decisions (PR2-M3). Same-origin form POST -> exactly one API call. The API
 * enforces the QA grant, jurisdiction, separation of duties (also in the database), the
 * survey state, the capture version and idempotency; this handler checks only CSRF and
 * the form shape, and redirects back with an outcome CODE.
 */
export async function POST(request: Request, context: { params: Promise<{ id: string }> }) {
  const { id } = await context.params;
  if (!isUuid(id)) {
    return new Response('Not found.', { status: 404 });
  }
  if (!isSameOrigin(request)) {
    return forbiddenOrigin();
  }
  const page = `/survey-qa/surveys/${id}`;
  const signIn = await requirePortalSession(page);
  if (signIn !== null) {
    return signIn;
  }
  const form = await request.formData();
  const action = ACTIONS[field(form, 'action') ?? ''];
  const expectedSurveyVersion = intField(form, 'expectedSurveyVersion');
  if (action === undefined || expectedSurveyVersion === null) {
    return back(page, { error: 'invalid_form' });
  }
  if (action.path === 'return' && field(form, 'reason') === null) {
    return back(page, { error: 'reason_required' });
  }
  const outcome = await postDecision(
    `/api/v1/survey-qa/surveys/${id}/${action.path}`,
    { expectedSurveyVersion, ...action.body(form) },
    action.path === 'start' ? null : idempotencyKey(form),
  );
  return back(page, outcome.ok ? { ok: action.ok } : { error: outcome.code });
}
