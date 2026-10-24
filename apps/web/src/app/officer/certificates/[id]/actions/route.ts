import { authenticatedFetch } from '@/lib/auth/apiClient';
import {
  isRevocationReasonCode,
  type CertificateVerification,
} from '@/lib/certificates/types';
import {
  back,
  field,
  forbiddenOrigin,
  idempotencyKey,
  isSameOrigin,
  isUuid,
  postDecision,
  requirePortalSession,
} from '@/lib/officer/actions';

const MAX_REASON_LENGTH = 2000;

/**
 * Certificate actions (PR1-M8): verify, revoke, and retry a failed ledger
 * submission.
 *
 * Same-origin form POST -> one API call. The API enforces the capability
 * (certificate:view / certificate:revoke / certificate:issue), the lifecycle
 * rules and the audit trail. The portal only checks that the form is complete
 * and forwards the fields the API contract accepts. The redirect carries an
 * outcome CODE only, never free text.
 */
export async function POST(request: Request, context: { params: Promise<{ id: string }> }) {
  const { id } = await context.params;
  if (!isUuid(id)) {
    return new Response('Not found.', { status: 404 });
  }
  if (!isSameOrigin(request)) {
    return forbiddenOrigin();
  }
  const page = `/officer/certificates/${id}`;
  const signIn = await requirePortalSession(page);
  if (signIn !== null) {
    return signIn;
  }
  const form = await request.formData();

  switch (field(form, 'action')) {
    case 'VERIFY': {
      const result = await authenticatedFetch<CertificateVerification>(
        `/api/v1/certificates/${id}/verify`,
        { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' },
      );
      if (!result.ok || result.data === null) {
        if (result.status === 401) {
          return back(page, { error: 'not_signed_in' });
        }
        if (result.status === 0) {
          return back(page, { error: 'api_unreachable' });
        }
        return back(page, { error: result.code ?? `http_${result.status}` });
      }
      return back(page, { ok: `certificate_verify_${result.data.result.toLowerCase()}` });
    }
    case 'REVOKE': {
      const key = idempotencyKey(form);
      if (key === null) {
        return back(page, { error: 'idempotency_key_required' });
      }
      const reasonCode = field(form, 'reasonCode');
      if (reasonCode === null || !isRevocationReasonCode(reasonCode)) {
        return back(page, { error: 'reason_code_invalid' });
      }
      const reason = field(form, 'reason');
      if (reason === null) {
        return back(page, { error: 'reason_required' });
      }
      if (reason.length > MAX_REASON_LENGTH) {
        return back(page, { error: 'text_too_long' });
      }
      const outcome = await postDecision(
        `/api/v1/certificates/${id}/revoke`,
        { reasonCode, reason, processNow: true },
        key,
      );
      return back(page, outcome.ok ? { ok: 'certificate_revoked' } : { error: outcome.code });
    }
    case 'RETRY_ISSUE':
    case 'RETRY_REVOKE': {
      const kind = field(form, 'action') === 'RETRY_ISSUE' ? 'ISSUE' : 'REVOKE';
      const outcome = await postDecision(
        `/api/v1/certificates/${id}/ledger/retry`,
        { kind, processNow: true },
        null,
      );
      return back(
        page,
        outcome.ok ? { ok: 'certificate_retry_requested' } : { error: outcome.code },
      );
    }
    default:
      return back(page, { error: 'invalid_form' });
  }
}
