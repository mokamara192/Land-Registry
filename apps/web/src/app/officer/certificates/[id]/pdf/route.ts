import { NextResponse } from 'next/server';

import { authenticatedRawFetch } from '@/lib/auth/apiClient';
import { back, isUuid, requirePortalSession } from '@/lib/officer/actions';

/** Only a plain `attachment; filename="<safe>.pdf"` header is passed through. */
const DISPOSITION_PATTERN = /^attachment; filename="[A-Za-z0-9._-]{1,80}\.pdf"$/;

function errorCode(payload: unknown): string | null {
  if (typeof payload !== 'object' || payload === null || !('error' in payload)) {
    return null;
  }
  const code = (payload as { error: { code?: unknown } }).error?.code;
  return typeof code === 'string' ? code : null;
}

/**
 * Officer certificate PDF download (PR1-M8).
 *
 * The API authorises the request (certificate:view), serves the bytes only if
 * they still match the recorded SHA-256, and audits the download. This handler
 * relays those exact bytes; the bearer token never leaves the server and the
 * file is not cached or stored by the portal.
 */
export async function GET(_request: Request, context: { params: Promise<{ id: string }> }) {
  const { id } = await context.params;
  if (!isUuid(id)) {
    return new NextResponse('Not found.', { status: 404 });
  }
  const page = `/officer/certificates/${id}`;
  const signIn = await requirePortalSession(page);
  if (signIn !== null) {
    return signIn;
  }

  const upstream = await authenticatedRawFetch(`/api/v1/certificates/${id}/pdf`, {
    headers: { Accept: 'application/pdf, application/json' },
  });
  if (upstream === null) {
    return back(page, { error: 'certificate_file_unavailable' });
  }
  const contentType = upstream.headers.get('content-type') ?? '';
  if (upstream.status !== 200 || !contentType.startsWith('application/pdf') || upstream.body === null) {
    const payload: unknown = await upstream.json().catch(() => null);
    if (upstream.status === 401) {
      return back(page, { error: 'not_signed_in' });
    }
    return back(page, { error: errorCode(payload) ?? 'certificate_file_unavailable' });
  }

  const disposition = upstream.headers.get('content-disposition') ?? '';
  const headers = new Headers({
    'Content-Type': 'application/pdf',
    'Content-Disposition': DISPOSITION_PATTERN.test(disposition)
      ? disposition
      : 'attachment; filename="certificate.pdf"',
    'Cache-Control': 'no-store',
    'X-Content-Type-Options': 'nosniff',
  });
  const length = upstream.headers.get('content-length');
  if (length !== null && /^[0-9]{1,10}$/.test(length)) {
    headers.set('Content-Length', length);
  }
  return new NextResponse(upstream.body, { status: 200, headers });
}
