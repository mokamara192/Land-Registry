import { NextResponse } from 'next/server';

import { PUBLIC_ID_PATTERN, PUBLIC_PDF_MAX_BYTES, postPublicPdfCheck } from '@/lib/api';
import { publicBaseUrl } from '@/lib/auth/oidc';
import { forbiddenOrigin, isSameOrigin } from '@/lib/officer/actions';

const CODE_PATTERN = /^[a-z_]{1,64}$/;
/** Multipart framing overhead allowed on top of the file itself before refusing unread. */
const MULTIPART_OVERHEAD_BYTES = 64 * 1024;

function redirectTo(publicId: string, params: Record<string, string>): NextResponse {
  const url = new URL(`/verify/${encodeURIComponent(publicId)}`, publicBaseUrl());
  for (const [key, value] of Object.entries(params)) {
    url.searchParams.set(key, value);
  }
  return NextResponse.redirect(url, 303);
}

/**
 * Public PDF integrity check (PR1-M8). No login.
 *
 * Same-origin multipart POST -> the file is relayed in memory to the API,
 * which hashes and discards it. The portal never writes the file anywhere.
 * The redirect carries a fixed outcome CODE only.
 */
export async function POST(request: Request, context: { params: Promise<{ publicId: string }> }) {
  const { publicId: raw } = await context.params;
  const publicId = raw.slice(0, 64);
  if (!PUBLIC_ID_PATTERN.test(publicId)) {
    return redirectTo(publicId, { error: 'pdf_invalid' });
  }
  if (!isSameOrigin(request)) {
    return forbiddenOrigin();
  }

  const declared = Number(request.headers.get('content-length') ?? '0');
  if (Number.isFinite(declared) && declared > PUBLIC_PDF_MAX_BYTES + MULTIPART_OVERHEAD_BYTES) {
    return redirectTo(publicId, { error: 'file_too_large' });
  }

  let form: FormData;
  try {
    form = await request.formData();
  } catch {
    return redirectTo(publicId, { error: 'upload_invalid' });
  }
  const file = form.get('file');
  if (!(file instanceof Blob) || file.size === 0) {
    return redirectTo(publicId, { error: 'empty_file' });
  }
  if (file.size > PUBLIC_PDF_MAX_BYTES) {
    return redirectTo(publicId, { error: 'file_too_large' });
  }

  const outcome = await postPublicPdfCheck(publicId, file);
  if (outcome.kind === 'error') {
    return redirectTo(publicId, {
      error: CODE_PATTERN.test(outcome.code) ? outcome.code : 'unexpected_response',
    });
  }
  const params: Record<string, string> = { pdf: outcome.data.result.toLowerCase() };
  if (outcome.data.result === 'MATCH') {
    const status = outcome.data.certificateStatus;
    if (status === 'REVOKED' || status === 'SUPERSEDED') {
      params.status = status.toLowerCase();
    }
  }
  return redirectTo(publicId, params);
}
