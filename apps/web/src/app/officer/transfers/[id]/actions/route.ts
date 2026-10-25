import { authenticatedFetch } from '@/lib/auth/apiClient';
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
import type {
  ReplacementCertificateResult,
  TransferVerification,
} from '@/lib/transfers/types';

const MAX_TEXT_LENGTH = 2000;

/** Map a non-OK API result to an outcome code (never free text). */
function failureCode(status: number, code: string | null | undefined): string {
  if (status === 401) {
    return 'not_signed_in';
  }
  if (status === 0) {
    return 'api_unreachable';
  }
  return code ?? `http_${status}`;
}

function replacementOutcome(status: string): { ok: string } | { error: string } {
  if (status === 'ISSUED') {
    return { ok: 'transfer_replacement_issued' };
  }
  if (status === 'PENDING_ANCHOR' || status === 'PREPARING') {
    return { ok: 'transfer_replacement_pending' };
  }
  if (status === 'WAITING_FOR_TRANSFER_ANCHOR') {
    return { error: 'transfer_replacement_waiting' };
  }
  return { error: 'transfer_replacement_blocked' };
}

/**
 * Ownership transfer actions (PR1-M9): start review, approve, reject, verify,
 * retry the ledger submission, issue the replacement certificate.
 *
 * Same-origin form POST -> one API call. The API enforces the capability
 * (transfer:review / transfer:approve / blockchain:verify /
 * blockchain:anchor-request / certificate:issue), separation of duties, the
 * state machine, the stale-ownership check and the audit trail. The portal
 * forwards only the fields the API contract accepts and redirects back with an
 * outcome CODE.
 */
export async function POST(request: Request, context: { params: Promise<{ id: string }> }) {
  const { id } = await context.params;
  if (!isUuid(id)) {
    return new Response('Not found.', { status: 404 });
  }
  if (!isSameOrigin(request)) {
    return forbiddenOrigin();
  }
  const page = `/officer/transfers/${id}`;
  const signIn = await requirePortalSession(page);
  if (signIn !== null) {
    return signIn;
  }
  const form = await request.formData();
  const base = `/api/v1/officer/transfers/${id}`;

  switch (field(form, 'action')) {
    case 'START_REVIEW': {
      const expectedVersion = intField(form, 'expectedVersion');
      if (expectedVersion === null) {
        return back(page, { error: 'invalid_form' });
      }
      const outcome = await postDecision(`${base}/start-review`, { expectedVersion }, null);
      return back(page, outcome.ok ? { ok: 'transfer_review_started' } : { error: outcome.code });
    }
    case 'APPROVE_TRANSFER': {
      const key = idempotencyKey(form);
      const expectedVersion = intField(form, 'expectedVersion');
      if (key === null) {
        return back(page, { error: 'idempotency_key_required' });
      }
      if (expectedVersion === null) {
        return back(page, { error: 'invalid_form' });
      }
      const approvalNote = field(form, 'approvalNote');
      const internalNote = field(form, 'internalNote');
      if ((approvalNote?.length ?? 0) > MAX_TEXT_LENGTH || (internalNote?.length ?? 0) > MAX_TEXT_LENGTH) {
        return back(page, { error: 'text_too_long' });
      }
      const outcome = await postDecision(
        `${base}/approve`,
        { expectedVersion, approvalNote, internalNote, processNow: true },
        key,
      );
      return back(page, outcome.ok ? { ok: 'transfer_approved' } : { error: outcome.code });
    }
    case 'REJECT_TRANSFER': {
      const key = idempotencyKey(form);
      const expectedVersion = intField(form, 'expectedVersion');
      if (key === null) {
        return back(page, { error: 'idempotency_key_required' });
      }
      if (expectedVersion === null) {
        return back(page, { error: 'invalid_form' });
      }
      const reason = field(form, 'reason');
      if (reason === null) {
        return back(page, { error: 'reason_required' });
      }
      const internalNote = field(form, 'internalNote');
      if (reason.length > MAX_TEXT_LENGTH || (internalNote?.length ?? 0) > MAX_TEXT_LENGTH) {
        return back(page, { error: 'text_too_long' });
      }
      const outcome = await postDecision(
        `${base}/reject`,
        { expectedVersion, reason, internalNote },
        key,
      );
      return back(page, outcome.ok ? { ok: 'transfer_rejected' } : { error: outcome.code });
    }
    case 'VERIFY_TRANSFER': {
      const result = await authenticatedFetch<TransferVerification>(`${base}/verify`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: '{}',
      });
      if (!result.ok || result.data === null) {
        return back(page, { error: failureCode(result.status, result.code) });
      }
      return back(page, { ok: `transfer_verify_${result.data.result.toLowerCase()}` });
    }
    case 'RETRY_ANCHOR': {
      const outcome = await postDecision(`${base}/ledger/retry`, { processNow: true }, null);
      return back(page, outcome.ok ? { ok: 'transfer_retry_requested' } : { error: outcome.code });
    }
    case 'ISSUE_REPLACEMENT': {
      // No Idempotency-Key: the API derives one per transfer, so this request and the
      // worker converge on the same replacement certificate.
      const result = await authenticatedFetch<ReplacementCertificateResult>(
        `${base}/replacement-certificate`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ processNow: true }),
        },
      );
      if (!result.ok || result.data === null) {
        return back(page, { error: failureCode(result.status, result.code) });
      }
      return back(page, replacementOutcome(result.data.status));
    }
    default:
      return back(page, { error: 'invalid_form' });
  }
}
