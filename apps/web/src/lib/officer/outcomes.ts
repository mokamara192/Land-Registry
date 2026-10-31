import { ACCESS_OUTCOME_TEXT } from '@/lib/access/outcomes';
import { CADASTRE_OUTCOME_TEXT } from '@/lib/cadastre/outcomes';
import { REGISTER_OUTCOME_TEXT } from '@/lib/register/outcomes';
import { CERTIFICATE_OUTCOME_TEXT } from '@/lib/certificates/outcomes';
import { TRANSFER_OUTCOME_TEXT } from '@/lib/transfers/outcomes';

/**
 * Fixed wording for officer action outcome codes (PR1-M6).
 *
 * Route handlers redirect back with a CODE only. Unknown codes fall back to a
 * generic line, so a page never echoes text it did not author.
 */
const OUTCOME_TEXT: Record<string, string> = {
  review_started: 'Review started. The case is now under review.',
  survey_assigned: 'Survey assigned.',
  survey_accepted: 'Survey evidence accepted. The case awaits a registration decision.',
  correction_requested: 'Correction requested. A new survey revision has been assigned.',
  survey_rejected: 'Survey evidence rejected and retained. The case stays under review.',
  registration_approved:
    'Registration approved. A PROTOTYPE registered parcel and initial ownership were recorded. Its integrity record is created on the prototype ledger in the background.',
  anchor_requested:
    'Integrity record requested. The current ledger status is shown below; it may take a moment to confirm.',
  verify_match: 'Verified: the record, its snapshot and the ledger entry agree.',
  verify_mismatch:
    'Verification FAILED: the record no longer matches what was recorded on the ledger. Escalate to the national administrator.',
  verify_not_anchored: 'Not verifiable yet: no confirmed ledger entry exists for this parcel.',
  verify_ledger_unavailable:
    'The ledger could not be reached. Nothing was changed; try verifying again later.',
  verify_anchor_not_found:
    'The ledger has no entry for this record although one was recorded. Escalate to the national administrator.',
  parcel_not_registered: 'Only a registered parcel can have a ledger integrity record.',
  parcel_not_found: 'The parcel was not found.',
  registration_rejected: 'Registration rejected. No parcel or ownership was created.',
  review_state_invalid: 'That action is not permitted in the current state.',
  review_version_conflict:
    'The case changed since this page was loaded. Reload and review the latest version.',
  survey_version_conflict:
    'The survey changed since this page was loaded. Reload and review the latest capture.',
  survey_already_decided: 'This survey already has a recorded decision.',
  survey_already_assigned: 'An open survey is already assigned to this application.',
  survey_not_accepted: 'No accepted survey is linked to this application.',
  registration_precondition_failed: 'A registration precondition is not met.',
  registration_already_completed: 'A registration decision already exists for this application.',
  parcel_conflict:
    'The boundary intersects an active parcel. The PostGIS check refused the action.',
  registration_geometry_invalid: 'The accepted boundary is not a valid parcel geometry.',
  survey_geometry_invalid: 'The survey boundary is not a valid parcel geometry.',
  officer_forbidden: 'You are not permitted to take this action (separation of duties).',
  forbidden: 'The server refused: your role does not grant this capability.',
  reason_required: 'A reason is required for this decision.',
  idempotency_key_required: 'The form expired. Reload the page and try again.',
  idempotency_key_reused: 'The form was already used for a different decision. Reload the page.',
  evidence_unavailable: 'The evidence file is not available in storage.',
  text_too_long: 'A text field is too long (2000 characters maximum).',
  invalid_form: 'The form was incomplete. Reload the page and try again.',
  validation_error: 'The server rejected the submitted values.',
  reference_not_found: 'A referenced record does not exist.',
  not_found: 'The record was not found, or it is not visible to officers.',
  conflict: 'The request conflicts with the current state of the record.',
  spatial_conflict: 'The geometry conflicts with an existing active parcel.',
  dependency_unavailable: 'A required service is unavailable.',
  not_signed_in: 'Your session has ended. Sign in again.',
  api_unreachable: 'The API could not be reached.',
  // PR1-M8 certificate codes. Spread last but with no overlapping keys, so the
  // existing M6/M7 wording above is unchanged.
  ...CERTIFICATE_OUTCOME_TEXT,
  // PR1-M9 transfer codes (no overlapping keys either).
  ...TRANSFER_OUTCOME_TEXT,
  // PR2-M1 access-administration codes (no overlapping keys either).
  ...ACCESS_OUTCOME_TEXT,
  // PR2-M2 rights-register codes.
  ...REGISTER_OUTCOME_TEXT,
  // PR2-M3 QA, resurvey, boundary-proposal and field-evidence codes (no overlapping keys).
  ...CADASTRE_OUTCOME_TEXT,
};

export function outcomeText(code: string): string {
  return OUTCOME_TEXT[code] ?? 'The request was refused by the server.';
}
