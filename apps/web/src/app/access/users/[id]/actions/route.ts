import {
  back,
  field,
  forbiddenOrigin,
  intField,
  isSameOrigin,
  isUuid,
  postDecision,
  requirePortalSession,
} from '@/lib/officer/actions';
import { MEMBERSHIP_ROLES, ROLE_NAMES } from '@/lib/access/types';

const PERMISSION_PATTERN = /^[a-z_]{2,40}:[a-z_]{2,40}$/;
const UUID_TEXT = '[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}';
const PLACE_PATTERN = new RegExp(`^(NATIONAL|(DISTRICT|ADMIN_AREA|COMMUNITY):(${UUID_TEXT}))$`, 'i');

interface ScopeBody {
  readonly level: string;
  readonly districtId?: string;
  readonly administrativeAreaId?: string;
  readonly communityId?: string;
}

/** `NATIONAL` or `<LEVEL>:<uuid>` from a place selector into the API scope body. */
function scopeFromPlace(place: string | null): ScopeBody | null {
  if (place === null) {
    return null;
  }
  const match = PLACE_PATTERN.exec(place);
  if (match === null) {
    return null;
  }
  if ((match[1] ?? '').toUpperCase() === 'NATIONAL') {
    return { level: 'NATIONAL' };
  }
  const level = (match[2] ?? '').toUpperCase();
  const id = match[3] ?? '';
  if (level === 'DISTRICT') {
    return { level, districtId: id };
  }
  if (level === 'ADMIN_AREA') {
    return { level, administrativeAreaId: id };
  }
  return { level: 'COMMUNITY', communityId: id };
}

/** A 3–500 character reason, as the API requires. */
function reasonField(form: FormData): string | null {
  const reason = field(form, 'reason');
  return reason !== null && reason.length >= 3 && reason.length <= 500 ? reason : null;
}

function uuidField(form: FormData, name: string): string | null {
  const value = field(form, name);
  return value !== null && isUuid(value) ? value : null;
}

/**
 * Access-administration actions (PR2-M1): account status, realm roles, memberships,
 * jurisdiction scopes and permission grants.
 *
 * Same-origin form POST -> exactly one API call. The API enforces the permission
 * (user:manage / role:manage / membership:manage / grant:manage), national or
 * district jurisdiction, the self-administration refusal, the role ceiling and the
 * audit trail; Keycloak is changed only by the API's server-side service account.
 * The portal never holds a Keycloak credential. It forwards only the fields the API
 * contract accepts and redirects back with an outcome CODE.
 */
export async function POST(request: Request, context: { params: Promise<{ id: string }> }) {
  const { id } = await context.params;
  if (!isUuid(id)) {
    return new Response('Not found.', { status: 404 });
  }
  if (!isSameOrigin(request)) {
    return forbiddenOrigin();
  }
  const page = `/access/users/${id}`;
  const signIn = await requirePortalSession(page);
  if (signIn !== null) {
    return signIn;
  }
  const form = await request.formData();
  const reason = reasonField(form);
  if (reason === null) {
    return back(page, { error: 'reason_required' });
  }

  const done = (
    outcome: { ok: true } | { ok: false; code: string },
    okCode: string,
  ): Response => back(page, outcome.ok ? { ok: okCode } : { error: outcome.code });

  switch (field(form, 'action')) {
    case 'SET_STATUS': {
      const status = field(form, 'status');
      const expectedVersion = intField(form, 'expectedVersion');
      if ((status !== 'ACTIVE' && status !== 'DISABLED') || expectedVersion === null) {
        return back(page, { error: 'invalid_form' });
      }
      const outcome = await postDecision(
        `/api/v1/admin/users/${id}/status`,
        { status, reason, expectedVersion },
        null,
      );
      return done(outcome, status === 'ACTIVE' ? 'account_enabled' : 'account_disabled_done');
    }
    case 'ROLE': {
      const role = field(form, 'role');
      const operation = field(form, 'operation');
      if (
        role === null ||
        !(ROLE_NAMES as readonly string[]).includes(role) ||
        (operation !== 'ASSIGN' && operation !== 'REMOVE')
      ) {
        return back(page, { error: 'invalid_form' });
      }
      const outcome = await postDecision(
        `/api/v1/admin/users/${id}/roles`,
        { role, operation, reason },
        null,
      );
      return done(outcome, operation === 'ASSIGN' ? 'role_assigned' : 'role_removed');
    }
    case 'ADD_MEMBERSHIP': {
      const organizationId = uuidField(form, 'organizationId');
      const role = field(form, 'role');
      const scope = scopeFromPlace(field(form, 'place'));
      if (
        organizationId === null ||
        role === null ||
        !(MEMBERSHIP_ROLES as readonly string[]).includes(role) ||
        scope === null
      ) {
        return back(page, { error: 'invalid_form' });
      }
      const outcome = await postDecision(
        `/api/v1/admin/users/${id}/memberships`,
        { organizationId, role, scopes: [scope], reason },
        null,
      );
      return done(outcome, 'membership_added');
    }
    case 'END_MEMBERSHIP': {
      const membershipId = uuidField(form, 'membershipId');
      if (membershipId === null) {
        return back(page, { error: 'invalid_form' });
      }
      const outcome = await postDecision(
        `/api/v1/admin/memberships/${membershipId}/end`,
        { reason },
        null,
      );
      return done(outcome, 'membership_ended');
    }
    case 'ADD_SCOPE': {
      const membershipId = uuidField(form, 'membershipId');
      const scope = scopeFromPlace(field(form, 'place'));
      if (membershipId === null || scope === null) {
        return back(page, { error: 'invalid_form' });
      }
      const outcome = await postDecision(
        `/api/v1/admin/memberships/${membershipId}/scopes`,
        { scope, reason },
        null,
      );
      return done(outcome, 'scope_added');
    }
    case 'REVOKE_SCOPE': {
      const scopeId = uuidField(form, 'scopeId');
      if (scopeId === null) {
        return back(page, { error: 'invalid_form' });
      }
      const outcome = await postDecision(`/api/v1/admin/scopes/${scopeId}/revoke`, { reason }, null);
      return done(outcome, 'scope_revoked');
    }
    case 'GRANT': {
      const membershipId = uuidField(form, 'membershipId');
      const permission = field(form, 'permission');
      if (membershipId === null || permission === null || !PERMISSION_PATTERN.test(permission)) {
        return back(page, { error: 'invalid_form' });
      }
      const outcome = await postDecision(
        `/api/v1/admin/memberships/${membershipId}/grants`,
        { permission, reason },
        null,
      );
      return done(outcome, 'permission_granted');
    }
    case 'REVOKE_GRANT': {
      const grantId = uuidField(form, 'grantId');
      if (grantId === null) {
        return back(page, { error: 'invalid_form' });
      }
      const outcome = await postDecision(`/api/v1/admin/grants/${grantId}/revoke`, { reason }, null);
      return done(outcome, 'grant_revoked');
    }
    default:
      return back(page, { error: 'invalid_form' });
  }
}
