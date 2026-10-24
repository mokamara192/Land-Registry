import { randomUUID } from 'node:crypto';

import { NextResponse } from 'next/server';

import { authenticatedFetch } from '@/lib/auth/apiClient';
import { publicBaseUrl } from '@/lib/auth/oidc';
import { getSessionClaims } from '@/lib/auth/session';

/**
 * Server-side plumbing for officer decision forms (PR1-M6).
 *
 * Decisions are plain HTML form POSTs to route handlers, so they work without
 * client JavaScript and can be driven by the e2e script. The handler:
 *   1. refuses cross-site requests (Origin / Sec-Fetch-Site check, CSRF),
 *   2. requires a portal session (the API is still the authorisation boundary),
 *   3. forwards ONLY the decision fields the API contract accepts, plus the
 *      server-generated idempotency key from the form,
 *   4. redirects back to the page with an outcome CODE, never free text, so a
 *      crafted link cannot make the portal display arbitrary messages.
 */

const KEY_PATTERN = /^[A-Za-z0-9-]{8,100}$/;
const CODE_PATTERN = /^[a-z_]{1,64}$/;
const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** A fresh idempotency key, generated server-side when the form is rendered. */
export function newIdempotencyKey(): string {
  return `web-${randomUUID()}`;
}

export function isUuid(value: string): boolean {
  return UUID_PATTERN.test(value);
}

/** CSRF defence for form POSTs: the request must come from this portal's origin. */
export function isSameOrigin(request: Request): boolean {
  const expected = new URL(publicBaseUrl()).origin;
  const origin = request.headers.get('origin');
  if (origin !== null) {
    return origin === expected;
  }
  // Browsers always send Origin on POST; Sec-Fetch-Site is the fallback signal.
  return request.headers.get('sec-fetch-site') === 'same-origin';
}

export function field(form: FormData, name: string): string | null {
  const value = form.get(name);
  if (typeof value !== 'string') {
    return null;
  }
  const trimmed = value.trim();
  return trimmed.length > 0 ? trimmed : null;
}

export function intField(form: FormData, name: string): number | null {
  const raw = field(form, name);
  if (raw === null || !/^[0-9]{1,9}$/.test(raw)) {
    return null;
  }
  const parsed = Number.parseInt(raw, 10);
  return parsed >= 1 ? parsed : null;
}

export function idempotencyKey(form: FormData): string | null {
  const key = field(form, 'idempotencyKey');
  return key !== null && KEY_PATTERN.test(key) ? key : null;
}

/** Redirect (303, so the browser follows with GET) back to a portal page with an outcome. */
export function back(path: string, outcome: { ok: string } | { error: string }): NextResponse {
  const url = new URL(path, publicBaseUrl());
  if ('ok' in outcome) {
    url.searchParams.set('result', outcome.ok);
  } else {
    url.searchParams.set('error', CODE_PATTERN.test(outcome.error) ? outcome.error : 'failed');
  }
  return NextResponse.redirect(url, 303);
}

export function forbiddenOrigin(): NextResponse {
  return new NextResponse('Cross-site form submission refused.', { status: 403 });
}

export async function requirePortalSession(returnTo: string): Promise<NextResponse | null> {
  if ((await getSessionClaims()) !== null) {
    return null;
  }
  const url = new URL('/sign-in', publicBaseUrl());
  url.searchParams.set('redirectTo', returnTo);
  return NextResponse.redirect(url, 303);
}

/** POST JSON to the API with an Idempotency-Key, returning the error code on failure. */
export async function postDecision(
  path: string,
  body: Record<string, unknown>,
  key: string | null,
): Promise<{ ok: true } | { ok: false; code: string }> {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' };
  if (key !== null) {
    headers['Idempotency-Key'] = key;
  }
  const result = await authenticatedFetch<unknown>(path, {
    method: 'POST',
    headers,
    body: JSON.stringify(body),
  });
  if (result.ok) {
    return { ok: true };
  }
  if (result.status === 401) {
    return { ok: false, code: 'not_signed_in' };
  }
  if (result.status === 0) {
    return { ok: false, code: 'api_unreachable' };
  }
  return { ok: false, code: result.code ?? `http_${result.status}` };
}
