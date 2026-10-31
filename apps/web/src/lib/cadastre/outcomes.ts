/**
 * Fixed wording for PR2-M3 outcome codes: survey QA, the legacy QA route, resurvey
 * cases, boundary-correction proposals and field evidence. Route handlers redirect back
 * with a CODE only. No key here overlaps an officer, certificate, transfer, access or
 * register code.
 */
export const CADASTRE_OUTCOME_TEXT: Record<string, string> = {
  // Technical QA
  qa_started: 'Technical QA started. The survey is now in QA review.',
  qa_approved:
    'Technical QA approved. This is not registry acceptance: the registry review decides next.',
  qa_certified:
    'Technical QA approved and certified. This is not registry acceptance: the registry review decides next.',
  qa_returned:
    'Survey returned from QA. The revision is final; a new revision was assigned to the same surveyor.',
  qa_forbidden:
    'You cannot QA this survey: the surveyor who captured it never reviews it (separation of duties).',
  qa_checks_failed: 'Blocking QA checks failed. The survey can only be returned.',
  qa_state_invalid: 'That QA action is not permitted in the current survey state.',
  survey_qa_required:
    'The survey has not passed technical QA. Registry acceptance needs an approved QA review.',
  certify_forbidden: 'Certification needs the survey:certify grant.',
  // Legacy QA exception route
  legacy_qa_approved:
    'Legacy QA approval recorded as a separate, append-only decision. The historical acceptance is unchanged.',
  legacy_qa_not_approved:
    'Legacy QA refusal recorded. Registration stays refused until an approval of the current capture exists.',
  legacy_qa_not_applicable: 'The legacy QA route is only for ACCEPTED surveys.',
  legacy_qa_not_required:
    'This survey already has a QA basis (QA approval or PR1_PRE_QA). No legacy QA review applies.',
  legacy_qa_already_decided: 'This capture version already has a legacy QA decision.',
  separation_of_duties:
    'Separation of duties: you cannot take this action on a record you captured or requested.',
  // Resurvey cases
  resurvey_case_created:
    'Resurvey case opened. It records evidence only; the registered parcel is unchanged.',
  resurvey_case_exists: 'This parcel already has an open resurvey case.',
  // The API code is `parcel_not_registered`; the case form maps it to this key because
  // the officer wording of that code is about ledger records.
  case_parcel_not_registered: 'A resurvey case is opened only for a REGISTERED parcel.',
  case_parcel_not_found: 'No such parcel in your jurisdiction.',
  resurvey_survey_assigned: 'Resurvey assigned to the surveyor.',
  resurvey_accepted:
    'Resurvey accepted by the registry review. The registered boundary is unchanged.',
  resurvey_correction_requested: 'Correction requested. A new resurvey revision was assigned.',
  resurvey_rejected: 'Resurvey rejected. The evidence is retained; the case stays open.',
  resurvey_case_closed: 'Resurvey case closed.',
  case_state_invalid: 'That action is not permitted in the current case state.',
  case_version_conflict: 'The case changed since this page was loaded. Reload it first.',
  case_has_open_survey: 'Finish or decide the open survey before closing the case.',
  surveyor_not_eligible:
    'The surveyor holds no active surveyor membership covering this parcel.',
  // Boundary-correction proposals (never applied in PR2-M3)
  proposal_created:
    'Boundary-correction PROPOSAL recorded. Proposed — not applied; the registered boundary is unchanged.',
  proposal_review_started: 'Proposal review started.',
  proposal_rejected: 'Proposal rejected. It stays on record; nothing was applied.',
  proposal_withdrawn: 'Proposal withdrawn. It stays on record; nothing was applied.',
  proposal_note_added: 'Review note added.',
  proposal_exists: 'This parcel already has an open boundary proposal.',
  proposal_state_invalid: 'That action is not permitted in the current proposal state.',
  proposal_version_conflict: 'The proposal changed since this page was loaded. Reload it first.',
  proposal_geometry_invalid:
    'The accepted resurvey boundary is invalid or overlaps another parcel; no proposal was recorded.',
  // Field evidence
  evidence_recorded: 'Field evidence recorded. Only metadata and a SHA-256 are stored.',
  evidence_superseded: 'Evidence superseded. It stays on record with the reason.',
  evidence_not_found: 'The evidence item was not found.',
  survey_immutable: 'Evidence can be added only while the survey is open for capture.',
  // File refusals are mapped to this key by the evidence forms (the certificate wording
  // of `file_too_large` / `unsupported_file_type` is PDF-specific).
  evidence_file_rejected:
    'The evidence file was refused: it must be a PDF, JPEG or PNG within the size limit, and its content must match its type.',
  location_invalid: 'Give both longitude and latitude (WGS 84), or neither.',
  location_outside_measurement_zone:
    'The location lies outside the configured measurement zone (ADR-0009).',
  storage_write_failed: 'The evidence file could not be stored. Nothing was recorded.',
};

/** API file-refusal codes shown with the evidence wording instead of the certificate one. */
export const EVIDENCE_FILE_CODES: readonly string[] = [
  'empty_file',
  'file_too_large',
  'unsupported_file_type',
  'file_type_not_allowed_here',
  'content_type_mismatch',
];
