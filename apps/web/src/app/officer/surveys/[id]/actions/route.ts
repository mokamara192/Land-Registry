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

/** Form action → API path segment and success outcome code. */
const DECISIONS: Record<string, { path: string; ok: string }> = {
  ACCEPT_SURVEY: { path: 'accept', ok: 'survey_accepted' },
  REQUEST_CORRECTION: { path: 'request-correction', ok: 'correction_requested' },
  REJECT_SURVEY: { path: 'reject', ok: 'survey_rejected' },
};

/**
 * Survey decisions (PR1-M6). Same-origin form POST → one API call. The API
 * enforces capability, separation of duties, state, both versions and
 * idempotency; this handler enforces only CSRF and the form shape.
 */
export async function POST(request: Request, context: { params: Promise<{ id: string }> }) {
  const { id } = await context.params;
  if (!isUuid(id)) {
    return new Response('Not found.', { status: 404 });
  }
  if (!isSameOrigin(request)) {
    return forbiddenOrigin();
  }
  const page = `/officer/surveys/${id}`;
  const signIn = await requirePortalSession(page);
  if (signIn !== null) {
    return signIn;
  }

  const form = await request.formData();
  const decision = DECISIONS[field(form, 'action') ?? ''];
  const expectedApplicationVersion = intField(form, 'expectedApplicationVersion');
  const expectedSurveyVersion = intField(form, 'expectedSurveyVersion');
  if (decision === undefined || expectedApplicationVersion === null || expectedSurveyVersion === null) {
    return back(page, { error: 'invalid_form' });
  }

  const outcome = await postDecision(
    `/api/v1/officer/surveys/${id}/${decision.path}`,
    {
      expectedApplicationVersion,
      expectedSurveyVersion,
      reason: field(form, 'reason'),
      internalNote: field(form, 'internalNote'),
    },
    idempotencyKey(form),
  );
  return back(page, outcome.ok ? { ok: decision.ok } : { error: outcome.code });
}
