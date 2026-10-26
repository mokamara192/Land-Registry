/**
 * Fixed wording for access-administration outcome codes (PR2-M1).
 *
 * Route handlers redirect back with a CODE only (see `lib/officer/actions.ts`).
 * No key here overlaps an existing officer, certificate or transfer code.
 */
export const ACCESS_OUTCOME_TEXT: Record<string, string> = {
  account_enabled: 'Account enabled in the registry and in Keycloak.',
  account_disabled_done:
    'Account disabled in the registry and in Keycloak. Its sessions were ended and it holds no permission from its next request.',
  role_assigned: 'Realm role assigned in Keycloak.',
  role_removed:
    'Realm role removed in Keycloak. Memberships for that role were ended with their scopes and grants.',
  membership_added: 'Membership added with its jurisdiction scope.',
  membership_ended: 'Membership ended. Its scopes and grants were revoked with it.',
  scope_added: 'Jurisdiction scope added. It applies from the next request.',
  scope_revoked: 'Jurisdiction scope revoked. It no longer applies from the next request.',
  permission_granted: 'Permission granted. It applies from the next request.',
  grant_revoked: 'Permission grant revoked. It no longer applies from the next request.',
  self_administration_forbidden:
    'You cannot change your own account, roles, memberships, scopes or grants (separation of duties).',
  outside_jurisdiction: 'The server refused: this record is outside your jurisdiction.',
  account_disabled: 'The server refused: your account is disabled.',
  version_conflict: 'The account changed since this page was loaded. Reload and try again.',
  no_change: 'Nothing changed: the account is already in that state.',
  invalid_status: 'The requested account status is not valid.',
  invalid_role: 'That role is not one of the six application roles, or takes no membership.',
  invalid_operation: 'The requested role operation is not valid.',
  invalid_scope: 'The jurisdiction scope is not valid for this organization.',
  scope_required: 'A membership needs at least one jurisdiction scope.',
  scope_outside_organization:
    'A district office can only hold jurisdiction inside its own district.',
  scope_exists: 'The membership already holds this scope.',
  organization_role_mismatch: 'This role cannot be held in this type of organization.',
  membership_exists: 'The user already holds this role in this organization.',
  membership_ended_already: 'The membership has already ended.',
  already_ended: 'The membership has already ended.',
  already_revoked: 'That scope or grant has already been revoked.',
  role_not_held: 'Assign the realm role first, then add the membership.',
  permission_not_grantable:
    "This permission is outside the role's ceiling and cannot be granted to this membership.",
  grant_exists: 'The membership already holds this grant.',
  identity_admin_unavailable:
    'The identity provider could not be reached. Nothing was changed; try again later.',
  user_account_not_found: 'The account was not found.',
  user_membership_not_found: 'The membership was not found.',
  membership_scope_not_found: 'The scope was not found.',
  permission_grant_not_found: 'The grant was not found.',
  organization_not_found: 'The organization was not found.',
};
