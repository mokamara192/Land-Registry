import { postEvidence, supersedeEvidence } from '@/lib/cadastre/evidence';
import {
  back,
  field,
  forbiddenOrigin,
  intField,
  isSameOrigin,
  isUuid,
  postDecision,
  requirePortalSession,
} from '@/lib/officer/actions';

const TRANSITIONS: Record<string, { path: string; ok: string; reason: boolean }> = {
  START_REVIEW: { path: 'start-review', ok: 'proposal_review_started', reason: false },
  REJECT: { path: 'reject', ok: 'proposal_rejected', reason: true },
  WITHDRAW: { path: 'withdraw', ok: 'proposal_withdrawn', reason: true },
};

/**
 * Boundary-correction proposal actions (PR2-M3): start review, add a note, reject,
 * withdraw, record and supersede evidence. There is no approve or apply action anywhere.
 * Same-origin form POST -> exactly one API call; the API enforces correction:review /
 * correction:request, jurisdiction, reviewer separation (also in the database), state and
 * version.
 */
export async function POST(request: Request, context: { params: Promise<{ id: string }> }) {
  const { id } = await context.params;
  if (!isUuid(id)) {
    return new Response('Not found.', { status: 404 });
  }
  if (!isSameOrigin(request)) {
    return forbiddenOrigin();
  }
  const page = `/officer/boundary-proposals/${id}`;
  const signIn = await requirePortalSession(page);
  if (signIn !== null) {
    return signIn;
  }
  const form = await request.formData();
  const base = `/api/v1/boundary-corrections/${id}`;
  const action = field(form, 'action') ?? '';
  const done = (outcome: { ok: true } | { ok: false; code: string }, okCode: string) =>
    back(page, outcome.ok ? { ok: okCode } : { error: outcome.code });

  const transition = TRANSITIONS[action];
  if (transition !== undefined) {
    const expectedVersion = intField(form, 'expectedVersion');
    const reason = field(form, 'reason');
    if (expectedVersion === null) {
      return back(page, { error: 'invalid_form' });
    }
    if (transition.reason && reason === null) {
      return back(page, { error: 'reason_required' });
    }
    const outcome = await postDecision(
      `${base}/${transition.path}`,
      transition.reason ? { expectedVersion, reason } : { expectedVersion },
      null,
    );
    return done(outcome, transition.ok);
  }
  switch (action) {
    case 'ADD_NOTE': {
      const note = field(form, 'note');
      if (note === null) {
        return back(page, { error: 'invalid_form' });
      }
      return done(await postDecision(`${base}/notes`, { note }, null), 'proposal_note_added');
    }
    case 'ADD_EVIDENCE':
      return done(await postEvidence(`${base}/field-evidence`, form), 'evidence_recorded');
    case 'SUPERSEDE_EVIDENCE':
      return done(await supersedeEvidence(form), 'evidence_superseded');
    default:
      return back(page, { error: 'invalid_form' });
  }
}
