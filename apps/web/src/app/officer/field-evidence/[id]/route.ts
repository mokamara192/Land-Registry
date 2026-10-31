import { NextResponse } from 'next/server';

import { authenticatedFetch } from '@/lib/auth/apiClient';
import { back, isUuid, requirePortalSession } from '@/lib/officer/actions';
import type { EvidenceDownload } from '@/lib/officer/types';

/** Only portal pages that list field evidence may be returned to. */
const RETURN_TO = /^\/(survey-qa|officer)\/[A-Za-z0-9/_-]{1,160}$/;

/**
 * Field-evidence file download via a short-lived, audited API grant (PR2-M3). The API
 * checks the reader permission and the jurisdiction of the evidence's parent.
 */
export async function GET(request: Request, context: { params: Promise<{ id: string }> }) {
  const { id } = await context.params;
  if (!isUuid(id)) {
    return new NextResponse('Not found.', { status: 404 });
  }
  const from = new URL(request.url).searchParams.get('from');
  const page = from !== null && RETURN_TO.test(from) ? from : '/survey-qa';
  const signIn = await requirePortalSession(page);
  if (signIn !== null) {
    return signIn;
  }
  const grant = await authenticatedFetch<EvidenceDownload>(
    `/api/v1/field-evidence/${id}/download`,
  );
  if (!grant.ok || grant.data === null || !/^https?:\/\//.test(grant.data.url)) {
    return back(page, { error: grant.code ?? 'evidence_unavailable' });
  }
  return NextResponse.redirect(grant.data.url, 303);
}
