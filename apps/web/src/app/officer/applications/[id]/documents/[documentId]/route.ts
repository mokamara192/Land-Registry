import { NextResponse } from 'next/server';

import { authenticatedFetch } from '@/lib/auth/apiClient';
import { back, isUuid, requirePortalSession } from '@/lib/officer/actions';
import type { EvidenceDownload } from '@/lib/officer/types';

/**
 * Officer document download (PR1-M6). The API authorises the request and
 * returns a short-lived private grant; the browser is redirected to it. The
 * bearer token never leaves the server.
 */
export async function GET(
  _request: Request,
  context: { params: Promise<{ id: string; documentId: string }> },
) {
  const { id, documentId } = await context.params;
  if (!isUuid(id) || !isUuid(documentId)) {
    return new NextResponse('Not found.', { status: 404 });
  }
  const page = `/officer/applications/${id}`;
  const signIn = await requirePortalSession(page);
  if (signIn !== null) {
    return signIn;
  }
  const grant = await authenticatedFetch<EvidenceDownload>(
    `/api/v1/officer/applications/${id}/documents/${documentId}/download`,
  );
  if (!grant.ok || grant.data === null || !/^https?:\/\//.test(grant.data.url)) {
    return back(page, { error: grant.code ?? 'evidence_unavailable' });
  }
  return NextResponse.redirect(grant.data.url, 303);
}
