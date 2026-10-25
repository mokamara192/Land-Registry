/**
 * Fixed wording for PR1-M9 ownership transfer outcome codes.
 *
 * Route handlers redirect back with a CODE only; pages look the sentence up
 * here (merged into the officer vocabulary). Keys do not overlap the M6-M8
 * vocabularies, so their wording is unchanged.
 */
export const TRANSFER_OUTCOME_TEXT: Readonly<Record<string, string>> = {
  transfer_review_started: 'Review started. The transfer is now under officer review.',
  transfer_approved:
    'Transfer approved in the PROTOTYPE registry. The previous ownership was closed (kept in history), the new ownership is current, and the previous certificate is superseded. The ledger record and the replacement certificate status are shown below.',
  transfer_replayed:
    'This decision had already been recorded. Nothing new was changed; the current state is shown.',
  transfer_rejected:
    'Transfer rejected. Ownership, certificates and the ledger are unchanged.',
  transfer_retry_requested:
    'Ledger submission re-queued. The current status is shown below; it may take a moment to confirm.',
  transfer_replacement_issued: 'Replacement certificate issued and confirmed on the ledger.',
  transfer_replacement_pending:
    'Replacement certificate prepared. It becomes publicly valid once its own ledger record is confirmed.',
  transfer_replacement_waiting:
    'The transfer has no confirmed ledger record yet, so no replacement certificate can be issued. Nothing was created.',
  transfer_replacement_blocked:
    'The transfer or registration does not verify against the ledger, so no replacement certificate was issued. Escalate to the national administrator.',
  transfer_verify_match:
    'Verified: the live ownership records, the anchoring snapshot and the ledger record agree.',
  transfer_verify_mismatch:
    'Verification FAILED: the transfer no longer matches its ledger record. Nothing was repaired. Escalate to the national administrator.',
  transfer_verify_not_anchored:
    'Not verifiable yet: the transfer has no confirmed ledger record.',
  transfer_verify_anchor_not_found:
    'The ledger has no entry for this transfer although one was recorded. Escalate to the national administrator.',
  transfer_verify_ledger_unavailable:
    'The ledger could not be reached. Nothing was changed. Unavailable is not invalid; try again later.',
  transfer_not_found: 'The transfer was not found.',
  transfer_state_invalid: 'That action is not permitted in the current transfer state.',
  transfer_version_conflict:
    'The transfer changed since this page was loaded. Reload and review the latest version.',
  transfer_already_decided: 'This transfer already has a recorded decision.',
  transfer_stale:
    'The ownership of this parcel changed since the transfer was requested. The transfer cannot be approved.',
  transfer_not_eligible: 'The parcel no longer meets the transfer preconditions.',
  transfer_integrity_mismatch:
    'The registration or ownership chain does not verify against the ledger. The transfer is blocked pending investigation.',
  transfer_anchor_not_found: 'This transfer has no ledger record to retry.',
  transfer_anchor_not_retryable: 'That ledger submission is not in a retryable state.',
  transfer_not_approved: 'A replacement certificate follows an approved transfer only.',
  certificate_already_exists: 'Another current certificate exists for this parcel.',
};

/** Plain sentences for server warnings on the transfer workspace. */
export const TRANSFER_WARNING_TEXT: Readonly<Record<string, string>> = {
  ownership_changed_since_request:
    'The current ownership no longer matches the ownership this transfer was requested against.',
  registration_not_anchored: 'The registration has no confirmed ledger integrity record.',
  registration_integrity_mismatch:
    'The registration no longer matches its ledger integrity record.',
  previous_transfer_not_anchored: 'The previous transfer of this parcel is not yet anchored.',
  previous_transfer_integrity_mismatch:
    'The previous transfer of this parcel no longer matches its anchoring snapshot.',
  certificate_issuance_in_progress: 'A certificate for this parcel is still being issued.',
  transfer_anchor_failed_permanent:
    'The ledger record for this transfer FAILED permanently. Investigate before retrying; nothing on the ledger was overwritten.',
  transfer_anchor_pending:
    'The ledger record for this transfer is not confirmed yet. The ownership change is recorded in the registry database regardless.',
  replacement_certificate_pending:
    'No replacement certificate is issued yet. The previous certificate is superseded, so the parcel temporarily has no valid certificate.',
};

export function transferWarningText(code: string): string {
  return TRANSFER_WARNING_TEXT[code] ?? 'A transfer precondition needs attention.';
}
