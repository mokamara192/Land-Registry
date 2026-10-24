import { NextResponse } from 'next/server';

import { authenticatedFetch } from '@/lib/auth/apiClient';
import { back, isUuid, requirePortalSession } from '@/lib/officer/actions';
import type { EvidenceDownload } from '@/lib/officer/types';

/** Officer survey-photo download via a short-lived API grant (PR1-M6). */
export async function GET(
  _request: Request,
  context: { params: Promise<{ id: string; photoId: string }> },
) {
  const { id, photoId } = await context.params;
  if (!isUuid(id) || !isUuid(photoId)) {
    return new NextResponse('Not found.', { status: 404 });
  }
  const page = `/officer/surveys/${id}`;
  const signIn = await requirePortalSession(page);
  if (signIn !== null) {
    return signIn;
  }
  const grant = await authenticatedFetch<EvidenceDownload>(
    `/api/v1/officer/surveys/${id}/photos/${photoId}/download`,
  );
  if (!grant.ok || grant.data === null || !/^https?:\/\//.test(grant.data.url)) {
    return back(page, { error: grant.code ?? 'evidence_unavailable' });
  }
  return NextResponse.redirect(grant.data.url, 303);
}
