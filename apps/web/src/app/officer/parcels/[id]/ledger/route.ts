import { authenticatedFetch } from '@/lib/auth/apiClient';
import {
  back,
  field,
  forbiddenOrigin,
  isSameOrigin,
  isUuid,
  postDecision,
  requirePortalSession,
} from '@/lib/officer/actions';
import type { LedgerVerification } from '@/lib/officer/types';

/**
 * Ledger actions on a registered parcel (PR1-M7): request or retry anchoring,
 * and verify the record against the ledger.
 *
 * Same-origin form POST -> one API call. The API decides whether the action is
 * allowed (blockchain:anchor_request / blockchain:verify) and audits it. The
 * redirect carries an outcome CODE only, never free text.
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
  switch (field(form, 'action')) {
    case 'REQUEST_ANCHOR':
    case 'RETRY_ANCHOR': {
      const outcome = await postDecision(
        `/api/v1/parcels/${id}/ledger/anchor`,
        { processNow: true },
        null,
      );
      return back(page, outcome.ok ? { ok: 'anchor_requested' } : { error: outcome.code });
    }
    case 'VERIFY': {
      const result = await authenticatedFetch<LedgerVerification>(
        `/api/v1/parcels/${id}/ledger/verify`,
        { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' },
      );
      if (!result.ok || result.data === null) {
        return back(page, { error: result.code ?? `http_${result.status}` });
      }
      return back(page, { ok: `verify_${result.data.result.toLowerCase()}` });
    }
    default:
      return back(page, { error: 'invalid_form' });
  }
}
