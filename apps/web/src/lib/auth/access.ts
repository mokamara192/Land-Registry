import { cache } from 'react';

import { authenticatedFetch } from './apiClient';
import { getSessionClaims, type SessionClaims } from './session';

/**
 * The caller's CURRENT identity and permissions, read from the API (PR2-M1).
 *
 * The sign-in snapshot in the session cookie records who signed in. Permissions,
 * memberships and account status change while a session lives (a grant, a revoked
 * scope, a disabled account), and the API applies such a change to the very next
 * request. The portal therefore asks `/api/v1/me` once per server render (React
 * `cache` deduplicates the layout and page calls) and builds guards and navigation
 * from that answer.
 *
 * Fail closed: if the API cannot answer, the result carries no permission.
 */

export interface MembershipSummary {
  readonly organizationCode: string;
  readonly organizationType: string;
  readonly role: string;
  readonly scopes: readonly string[];
}

interface MeResponse {
  readonly subject: string;
  readonly username: string;
  readonly fullName: string | null;
  readonly email: string | null;
  readonly roles: readonly string[];
  readonly primaryRole: string | null;
  readonly capabilities: readonly string[];
  readonly accountStatus?: string;
  readonly memberships?: readonly MembershipSummary[];
}

export type LiveState = 'ok' | 'disabled' | 'signed_out' | 'unavailable';

export interface LiveSession extends SessionClaims {
  readonly state: LiveState;
  readonly accountStatus: string;
  readonly memberships: readonly MembershipSummary[];
}

function withoutPermissions(claims: SessionClaims, state: LiveState): LiveSession {
  return { ...claims, capabilities: [], state, accountStatus: 'UNKNOWN', memberships: [] };
}

/** Null when there is no portal session at all. */
export const getLiveSession = cache(async (): Promise<LiveSession | null> => {
  const claims = await getSessionClaims();
  if (claims === null) {
    return null;
  }
  const me = await authenticatedFetch<MeResponse>('/api/v1/me');
  if (me.status === 401) {
    return withoutPermissions(claims, 'signed_out');
  }
  if (!me.ok || me.data === null) {
    return withoutPermissions(claims, 'unavailable');
  }
  const data = me.data;
  if (data.subject !== claims.subject) {
    // The session's tokens belong to someone else: never mix two identities.
    return withoutPermissions(claims, 'unavailable');
  }
  const accountStatus = data.accountStatus ?? 'UNKNOWN';
  const disabled = accountStatus === 'DISABLED';
  return {
    ...claims,
    fullName: data.fullName,
    email: data.email,
    roles: data.roles,
    primaryRole: data.primaryRole,
    capabilities: disabled ? [] : data.capabilities,
    state: disabled ? 'disabled' : 'ok',
    accountStatus,
    memberships: disabled ? [] : (data.memberships ?? []),
  };
});
