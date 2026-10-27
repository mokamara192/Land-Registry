import { NextResponse } from 'next/server';

import {
  back,
  field,
  forbiddenOrigin,
  isSameOrigin,
  isUuid,
  requirePortalSession,
} from '@/lib/officer/actions';
import { authenticatedFetch } from '@/lib/auth/apiClient';
import { publicBaseUrl } from '@/lib/auth/oidc';

const CODE = /^[A-Z][A-Z_]{2,39}$/;

/**
 * Register a landholding group (PR2-M2). Same-origin form POST -> one API call. The API
 * enforces group:manage, the caller's jurisdiction over the chosen district, the
 * classification and the audit row. On success the browser lands on the new group.
 */
export async function POST(request: Request) {
  if (!isSameOrigin(request)) {
    return forbiddenOrigin();
  }
  const page = '/register/groups';
  const signIn = await requirePortalSession(page);
  if (signIn !== null) {
    return signIn;
  }
  const form = await request.formData();
  const name = field(form, 'name');
  const classificationCode = field(form, 'classificationCode');
  const districtId = field(form, 'districtId');
  const communityId = field(form, 'communityId');
  if (
    name === null ||
    classificationCode === null ||
    !CODE.test(classificationCode) ||
    districtId === null ||
    !isUuid(districtId) ||
    (communityId !== null && !isUuid(communityId))
  ) {
    return back(page, { error: 'invalid_form' });
  }
  const result = await authenticatedFetch<{ id: string }>('/api/v1/landholding-groups', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      name,
      classificationCode,
      districtId,
      communityId,
      evidenceReference: field(form, 'evidenceReference'),
      evidenceNote: field(form, 'evidenceNote'),
    }),
  });
  if (!result.ok || result.data === null) {
    const code = result.status === 401 ? 'not_signed_in' : (result.code ?? `http_${result.status}`);
    return back(page, { error: code });
  }
  const url = new URL(`/register/groups/${result.data.id}`, publicBaseUrl());
  url.searchParams.set('result', 'group_created');
  return NextResponse.redirect(url, 303);
}
