/**
 * Fixed wording for PR1-M8 certificate outcome codes.
 *
 * Route handlers redirect back with a CODE only; pages look the sentence up
 * here. Unknown codes fall back to a generic line, so no page ever echoes text
 * taken from a URL. `reason_required` and `idempotency_key_required` already
 * exist in the officer vocabulary (`lib/officer/outcomes.ts`) and are reused.
 */
export const CERTIFICATE_OUTCOME_TEXT: Readonly<Record<string, string>> = {
  // Officer successes
  certificate_issued:
    'Prototype certificate issued. Its ledger integrity record is confirmed and it can be verified publicly.',
  certificate_pending_anchor:
    'Prototype certificate prepared and its PDF stored. It becomes publicly verifiable once its ledger record is confirmed; the current status is shown below.',
  certificate_replayed:
    'This request had already been processed. The existing certificate is shown; nothing new was created.',
  certificate_revoked:
    'Certificate revoked. Public verification now reports it as REVOKED. The status of the ledger revocation record is shown below.',
  certificate_retry_requested:
    'Ledger submission re-queued. The current commitment status is shown below; it may take a moment to confirm.',
  // Officer verification results (one per internal result)
  certificate_verify_match:
    'Verified: the snapshot, the stored PDF, the ledger commitment and the registration all agree.',
  certificate_verify_mismatch:
    'Verification FAILED: the certificate no longer matches what was recorded. Escalate to the national administrator.',
  certificate_verify_not_anchored:
    'Not verifiable yet: the certificate has no confirmed ledger record.',
  certificate_verify_anchor_not_found:
    'The ledger has no entry for this certificate although one was recorded. Escalate to the national administrator.',
  certificate_verify_ledger_unavailable:
    'The ledger could not be reached. Nothing was changed; try verifying again later.',
  certificate_verify_artefact_unavailable:
    'The stored certificate file could not be read, so it could not be compared. Try again later.',
  certificate_verify_revoked:
    'This certificate is REVOKED. Its records are intact, but it must not be relied on.',
  certificate_verify_superseded:
    'This certificate is SUPERSEDED by a newer certificate and must not be relied on.',
  // Officer errors
  certificate_not_eligible:
    'The parcel does not meet the certificate issuance preconditions. The reasons are listed on the parcel page.',
  certificate_not_found: 'The certificate was not found.',
  certificate_not_available: 'No certificate file exists yet.',
  certificate_not_revocable: 'Only an issued certificate can be revoked.',
  certificate_already_revoked:
    'This certificate is already revoked (with a different reason). The original revocation stands.',
  reason_code_invalid: 'Choose one of the listed revocation reasons.',
  commitment_not_retryable: 'That ledger submission is not in a retryable state.',
  commitment_not_found: 'No such ledger submission exists for this certificate.',
  certificate_artefact_mismatch:
    'The stored certificate file failed its integrity check and was not served. Escalate to the national administrator.',
  certificate_file_unavailable: 'The certificate file could not be retrieved. Try again later.',
  certificate_snapshot_invalid:
    'The registration cannot be represented as a certificate. Nothing was issued.',
  certificate_render_failed: 'The certificate PDF could not be generated. Nothing was issued.',
  certificate_storage_unverified:
    'The stored certificate file could not be verified. Nothing was issued; try again.',
  certificate_number_unavailable: 'A certificate number could not be allocated. Try again.',
  // Public verification and file check
  rate_limited: 'Too many verification requests. Please wait a minute and try again.',
  empty_file: 'The selected file is empty. Choose the certificate PDF and try again.',
  file_too_large: 'The file is larger than the 2 MiB limit for a prototype certificate.',
  unsupported_file_type: 'Only PDF files can be checked.',
  pdf_match: 'This file is byte-for-byte identical to the issued prototype certificate.',
  pdf_match_revoked:
    'This file is the original certificate file, but the certificate has been REVOKED. Do not rely on it.',
  pdf_match_superseded:
    'This file is the original certificate file, but the certificate has been SUPERSEDED. Do not rely on it.',
  pdf_mismatch:
    'This file does NOT match the issued certificate. It may have been altered, or it belongs to a different certificate.',
  pdf_invalid: 'No valid prototype certificate matches this reference, so the file cannot be checked.',
  pdf_unavailable:
    'The file cannot be confirmed right now because the ledger could not be read. Try again later.',
  upload_invalid: 'The upload could not be read. Choose the certificate PDF and try again.',
  api_timeout: 'The registry did not answer in time. Try again later.',
  unexpected_response: 'The registry returned an unexpected answer. Try again later.',
};

/** Plain sentences for certificate eligibility problem codes (from the API). */
export const ELIGIBILITY_PROBLEM_TEXT: Readonly<Record<string, string>> = {
  parcel_not_registered: 'The parcel is not registered.',
  registration_decision_missing: 'No approved registration decision is recorded for this parcel.',
  ownership_missing: 'No current owner of record exists for this parcel.',
  ownership_changed:
    'The ownership recorded at registration is no longer fully current (ownership has changed).',
  registration_not_anchored:
    'The registration does not yet have a confirmed ledger integrity record.',
  certificate_already_exists: 'A current prototype certificate already exists for this parcel.',
  revocation_pending_on_ledger:
    'A certificate revocation is still waiting to be recorded on the ledger.',
  registration_verification_mismatch:
    'The registration no longer matches its ledger integrity record. Escalate to the national administrator.',
  registration_verification_ledger_unavailable:
    'The ledger could not be reached to confirm the registration. Try again later.',
  registration_verification_anchor_not_found:
    'The ledger has no entry for this registration although one was recorded.',
  registration_verification_not_anchored:
    'The registration has no confirmed ledger integrity record to verify.',
};

export function eligibilityProblemText(code: string): string {
  return ELIGIBILITY_PROBLEM_TEXT[code] ?? 'A certificate issuance precondition is not met.';
}

/** Public pages use only this vocabulary (never the officer one). */
export function publicOutcomeText(code: string): string {
  return CERTIFICATE_OUTCOME_TEXT[code] ?? 'The request could not be completed. Try again later.';
}
