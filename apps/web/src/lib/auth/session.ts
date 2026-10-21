import { createHmac, randomBytes, timingSafeEqual } from 'node:crypto';

import { cookies } from 'next/headers';

/**
 * Server-side session for the Next.js backend-for-frontend (ADR-0005).
 *
 * The browser only ever holds an httpOnly, Secure, SameSite cookie containing a
 * signed session payload. Access and refresh tokens never reach client-side
 * JavaScript, so an XSS flaw in the portal cannot exfiltrate a usable token.
 *
 * The cookie is signed (HMAC-SHA256) rather than encrypted, which is a
 * deliberate, documented limit: it guarantees integrity, not confidentiality.
 * Tokens are therefore NOT stored in the cookie — only a short-lived server
 * session identifier plus the claims the UI needs for rendering. The tokens
 * themselves live in the server-side store below.
 *
 * PR1 LIMITATION: the web session store is process-local memory and is valid
 * only for the single-process prototype deployment. Sessions are lost when the
 * web process restarts, and a second web instance would not see sessions
 * created by the first. This is NOT production-ready.
 *
 * PRODUCTION REQUIREMENT: any multi-instance deployment must replace this with
 * a shared server-side session store (for example Redis or the database). The
 * replacement must keep tokens server-side: the browser must still never
 * receive an access or refresh token. Recorded in SECURITY.md and
 * docs/security/SESSION-STORE.md.
 */

const SESSION_COOKIE = 'sl_dlrbvp_session';
const STATE_COOKIE = 'sl_dlrbvp_oidc_state';

/** Matches the Keycloak refresh-token window (8 hours). */
const SESSION_MAX_AGE_SECONDS = 8 * 60 * 60;

/**
 * Cookie security properties, and why each is set the way it is.
 *
 * `httpOnly: true`
 *   Always. Client-side JavaScript must never be able to read the session, and
 *   because the cookie holds only a session identifier, reading it would not
 *   yield a token anyway. Two layers, deliberately.
 *
 * `secure: NODE_ENV === 'production'`
 *   Conditional, and this is the one compromise. Local development runs over
 *   plain HTTP on loopback, where a Secure cookie would simply never be sent
 *   and login could not be exercised at all. Any deployment reachable over a
 *   network must run with NODE_ENV=production so the flag is set, and must
 *   terminate TLS. Recorded in SECURITY.md under known prototype weaknesses.
 *
 * `sameSite: 'lax'`
 *   Not 'strict'. The OIDC flow returns the user from Keycloak by a top-level
 *   cross-site redirect; under 'strict' the browser would withhold the cookie
 *   on that navigation and the callback could not find its own login state, so
 *   every sign-in would fail. 'lax' sends cookies on top-level GET navigations
 *   while still withholding them from cross-site subrequests and non-GET
 *   cross-site requests, which is the behaviour this flow needs. CSRF on the
 *   callback is handled separately and explicitly by the `state` parameter.
 *
 * `path: '/'`
 *   The session applies to the whole portal.
 */
const COOKIE_SECURITY = {
  httpOnly: true,
  sameSite: 'lax',
  secure: process.env.NODE_ENV === 'production',
  path: '/',
} as const;

export interface SessionClaims {
  readonly subject: string;
  readonly username: string;
  readonly fullName: string | null;
  readonly email: string | null;
  readonly roles: readonly string[];
  readonly primaryRole: string | null;
  readonly capabilities: readonly string[];
}

export interface StoredTokens {
  readonly accessToken: string;
  readonly refreshToken: string;
  /** Epoch milliseconds at which the access token expires. */
  readonly accessTokenExpiresAt: number;
  readonly idToken: string | null;
}

interface SessionRecord {
  readonly claims: SessionClaims;
  tokens: StoredTokens;
  readonly createdAt: number;
}

/**
 * In-process session store. See the PR1 LIMITATION note above.
 *
 * It is pinned to `globalThis` rather than held in a module-level `const`, and
 * that is load-bearing, not stylistic. Next.js compiles route handlers and
 * server components into SEPARATE server bundles, each of which gets its own
 * copy of this module's scope. With a plain module-level Map, the callback
 * route wrote the session into one instance while the `/officer` page read an
 * entirely different, empty one — so every login appeared to succeed and then
 * immediately bounced the user back to sign-in. `globalThis` is shared across
 * those bundles, giving exactly one store per process.
 */
declare global {
  var __slDlrbvpSessionStore: Map<string, SessionRecord> | undefined;
}

function sessionStore(): Map<string, SessionRecord> {
  if (globalThis.__slDlrbvpSessionStore === undefined) {
    globalThis.__slDlrbvpSessionStore = new Map<string, SessionRecord>();
  }
  return globalThis.__slDlrbvpSessionStore;
}

function sessionSecret(): string {
  const secret = process.env.WEB_SESSION_SECRET;
  if (!secret || secret.length < 16) {
    // Failing loudly beats silently signing with a weak or empty key.
    throw new Error(
      'WEB_SESSION_SECRET is missing or too short. Set it in .env (32+ random bytes).',
    );
  }
  return secret;
}

function sign(value: string): string {
  return createHmac('sha256', sessionSecret()).update(value).digest('base64url');
}

function signedValue(sessionId: string): string {
  return `${sessionId}.${sign(sessionId)}`;
}

function verifySignedValue(raw: string): string | null {
  const separator = raw.lastIndexOf('.');
  if (separator <= 0) {
    return null;
  }
  const sessionId = raw.slice(0, separator);
  const providedSignature = raw.slice(separator + 1);
  const expectedSignature = sign(sessionId);

  const provided = Buffer.from(providedSignature);
  const expected = Buffer.from(expectedSignature);
  // Constant-time compare so the signature cannot be guessed byte by byte.
  if (provided.length !== expected.length || !timingSafeEqual(provided, expected)) {
    return null;
  }
  return sessionId;
}

export async function createSession(claims: SessionClaims, tokens: StoredTokens): Promise<void> {
  const sessionId = randomBytes(32).toString('base64url');
  sessionStore().set(sessionId, { claims, tokens, createdAt: Date.now() });

  const cookieStore = await cookies();
  cookieStore.set(SESSION_COOKIE, signedValue(sessionId), {
    ...COOKIE_SECURITY,
    maxAge: SESSION_MAX_AGE_SECONDS,
  });
}

async function readSessionId(): Promise<string | null> {
  const cookieStore = await cookies();
  const raw = cookieStore.get(SESSION_COOKIE)?.value;
  if (!raw) {
    return null;
  }
  return verifySignedValue(raw);
}

export async function getSessionClaims(): Promise<SessionClaims | null> {
  const sessionId = await readSessionId();
  if (sessionId === null) {
    return null;
  }
  const record = sessionStore().get(sessionId);
  if (record === undefined) {
    return null;
  }
  if (Date.now() - record.createdAt > SESSION_MAX_AGE_SECONDS * 1000) {
    sessionStore().delete(sessionId);
    return null;
  }
  return record.claims;
}

export async function getSessionTokens(): Promise<StoredTokens | null> {
  const sessionId = await readSessionId();
  if (sessionId === null) {
    return null;
  }
  return sessionStore().get(sessionId)?.tokens ?? null;
}

export async function updateSessionTokens(tokens: StoredTokens): Promise<void> {
  const sessionId = await readSessionId();
  if (sessionId === null) {
    return;
  }
  const record = sessionStore().get(sessionId);
  if (record !== undefined) {
    record.tokens = tokens;
  }
}

export async function destroySession(): Promise<StoredTokens | null> {
  const sessionId = await readSessionId();
  const tokens = sessionId === null ? null : (sessionStore().get(sessionId)?.tokens ?? null);
  if (sessionId !== null) {
    sessionStore().delete(sessionId);
  }
  const cookieStore = await cookies();
  cookieStore.delete(SESSION_COOKIE);
  cookieStore.delete(STATE_COOKIE);
  return tokens;
}

// ---------------------------------------------------------------------------
// OIDC login state (CSRF protection + PKCE verifier)
// ---------------------------------------------------------------------------
export interface LoginState {
  readonly state: string;
  readonly codeVerifier: string;
  readonly redirectTo: string;
}

export async function storeLoginState(state: LoginState): Promise<void> {
  const cookieStore = await cookies();
  // The verifier must survive the round trip to Keycloak but must not be
  // readable by scripts, hence httpOnly and a deliberately short lifetime:
  // ten minutes is ample for a human to sign in, and limits how long a
  // half-finished login remains resumable.
  cookieStore.set(STATE_COOKIE, JSON.stringify(state), {
    ...COOKIE_SECURITY,
    maxAge: 600,
  });
}

export async function consumeLoginState(): Promise<LoginState | null> {
  const cookieStore = await cookies();
  const raw = cookieStore.get(STATE_COOKIE)?.value;
  cookieStore.delete(STATE_COOKIE);
  if (!raw) {
    return null;
  }
  try {
    const parsed: unknown = JSON.parse(raw);
    if (
      typeof parsed === 'object' &&
      parsed !== null &&
      typeof (parsed as LoginState).state === 'string' &&
      typeof (parsed as LoginState).codeVerifier === 'string'
    ) {
      return parsed as LoginState;
    }
    return null;
  } catch {
    return null;
  }
}

export const SESSION_COOKIE_NAME = SESSION_COOKIE;
