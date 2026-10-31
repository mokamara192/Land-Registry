import { NextResponse } from 'next/server';

import { authenticatedFetch } from '@/lib/auth/apiClient';
import { publicBaseUrl } from '@/lib/auth/oidc';
import {
  back,
  field,
  forbiddenOrigin,
  idempotencyKey,
  isSameOrigin,
  requirePortalSession,
} from '@/lib/officer/actions';

const PARCEL_REF = /^SL-[A-Z]{2,6}-[0-9]{6}$/;
/** API codes whose officer wording means something else; shown with case wording. */
const CASE_CODES: Record<string, string> = {
  parcel_not_registered: 'case_parcel_not_registered',
  parcel_not_found: 'case_parcel_not_found',
};

/**
 * Open a resurvey case (PR2-M3). Same-origin form POST -> one API call. The API enforces
 * survey:assign over the parcel's jurisdiction, the REGISTERED parcel rule, one open case
 * per parcel, idempotency and the audit row. On success the browser lands on the case.
 */
export async function POST(request: Request) {
  if (!isSameOrigin(request)) {
    return forbiddenOrigin();
  }
  const page = '/officer/resurvey-cases';
  const signIn = await requirePortalSession(page);
  if (signIn !== null) {
    return signIn;
  }
  const form = await request.formData();
  const parcelRef = field(form, 'parcelRef');
  const reason = field(form, 'reason');
  const key = idempotencyKey(form);
  if (parcelRef === null || !PARCEL_REF.test(parcelRef) || reason === null || key === null) {
    return back(page, { error: 'invalid_form' });
  }
  const result = await authenticatedFetch<{ case: { id: string } }>('/api/v1/resurvey-cases', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'Idempotency-Key': key },
    body: JSON.stringify({ parcelRef, reason }),
  });
  if (!result.ok || result.data === null) {
    const code = result.status === 401 ? 'not_signed_in' : (result.code ?? `http_${result.status}`);
    return back(page, { error: CASE_CODES[code] ?? code });
  }
  const url = new URL(`/officer/resurvey-cases/${result.data.case.id}`, publicBaseUrl());
  url.searchParams.set('result', 'resurvey_case_created');
  return NextResponse.redirect(url, 303);
}
