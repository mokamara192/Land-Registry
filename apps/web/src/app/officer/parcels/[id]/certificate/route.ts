import { authenticatedFetch } from '@/lib/auth/apiClient';
import type { IssueCertificateResult } from '@/lib/certificates/types';
import {
  back,
  field,
  forbiddenOrigin,
  idempotencyKey,
  isSameOrigin,
  isUuid,
  requirePortalSession,
} from '@/lib/officer/actions';

/**
 * Issue the prototype certificate of a registered parcel (PR1-M8).
 *
 * Same-origin form POST -> one idempotent API call. The API checks the
 * capability (certificate:issue), re-checks every eligibility precondition and
 * audits the request; the portal decides nothing. The redirect carries an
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
  const page = `/officer/parcels/${id}`;
  const signIn = await requirePortalSession(page);
  if (signIn !== null) {
    return signIn;
  }
  const form = await request.formData();
  const key = idempotencyKey(form);
  if (field(form, 'action') !== 'ISSUE_CERTIFICATE' || key === null) {
    return back(page, { error: 'invalid_form' });
  }

  const result = await authenticatedFetch<IssueCertificateResult>(
    `/api/v1/parcels/${id}/certificates`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'Idempotency-Key': key },
      body: JSON.stringify({ processNow: true }),
    },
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

  const certificate = result.data.certificate;
  if (!isUuid(certificate.id)) {
    return back(page, { error: 'unexpected_response' });
  }
  const outcome = result.data.replayed
    ? 'certificate_replayed'
    : certificate.status === 'ISSUED'
      ? 'certificate_issued'
      : 'certificate_pending_anchor';
  return back(`/officer/certificates/${certificate.id}`, { ok: outcome });
}
