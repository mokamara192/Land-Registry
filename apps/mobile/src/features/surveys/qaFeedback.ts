/**
 * PR2-M3 C-7: surveyor QA feedback (ADR-0022 C-7). Shared Android/iOS code (ADR-0001,
 * ADR-0011); no native module and no new dependency.
 *
 * Source of truth: the server. A QA return (`POST /api/v1/survey-qa/surveys/{id}/return`)
 * and a registry correction request both make the reviewed revision final
 * (`QA_RETURNED` / `CORRECTION_REQUESTED`) and open the next revision for the same
 * surveyor. The server writes that revision's `assignmentInstructions` as
 * `QA RETURNED (revision N): <reason>` or `CORRECTION REQUESTED (revision N): <reason>`,
 * and `GET /api/v1/surveys/assigned` returns it to the assigned surveyor only.
 *
 * Only the reason is shared with the surveyor. Reviewer comments, internal notes and the
 * reviewer's identity are never part of this contract, and this module does not ask for
 * them. It reads server text only: it never approves, returns or changes a survey.
 */

export type RevisionFeedbackKind = 'QA_RETURNED' | 'CORRECTION_REQUESTED';

export interface RevisionFeedback {
  readonly kind: RevisionFeedbackKind;
  /** The revision the feedback applies to. That revision is final and is never edited. */
  readonly reviewedRevision: number;
  /** The reason exactly as the reviewer entered it (the server keeps at most 2,000 characters). */
  readonly reason: string;
}

/** Where the displayed copy came from: the latest server list, or this device's encrypted store. */
export type FeedbackSource = 'SERVER' | 'DEVICE';

export interface FeedbackView {
  readonly kind: RevisionFeedbackKind;
  readonly title: string;
  readonly stateLine: string;
  readonly revisionLine: string;
  readonly reason: string;
  readonly sourceLine: string;
  readonly stale: boolean;
  readonly accessibilityLabel: string;
}

// Mirrors the f-strings in apps/api/app/services/survey_qa.py (QA return) and
// services/review.py / services/resurvey.py (registry correction request).
const FEEDBACK_PATTERN =
  /^(QA RETURNED|CORRECTION REQUESTED) \(revision ([1-9]\d{0,8})\): ([\s\S]*)$/;

const KIND_TEXT: Record<RevisionFeedbackKind, { readonly title: string; readonly state: string }> =
  {
    QA_RETURNED: { title: 'Returned by survey QA', state: 'QA_RETURNED' },
    CORRECTION_REQUESTED: {
      title: 'Correction requested by the registry',
      state: 'CORRECTION_REQUESTED',
    },
  };

export const SUBMITTED_OUTCOME_NOTICE =
  'Survey QA and registry decisions are not sent to this device. If this revision is returned, ' +
  'the next revision appears in My surveys with the reason. An approval is not shown here.';

/** Recognise server-written QA or correction feedback; anything else is ordinary instructions. */
export function parseRevisionFeedback(
  instructions: string | null | undefined,
): RevisionFeedback | null {
  if (typeof instructions !== 'string') return null;
  const match = FEEDBACK_PATTERN.exec(instructions);
  if (match === null) return null;
  const reason = (match[3] ?? '').trim();
  if (reason.length === 0) return null;
  return {
    kind: match[1] === 'QA RETURNED' ? 'QA_RETURNED' : 'CORRECTION_REQUESTED',
    reviewedRevision: Number(match[2]),
    reason,
  };
}

/** `2026-10-31T17:05:30.561Z` -> `2026-10-31 17:05 UTC`; null for anything that is not a date. */
export function formatRetrievedAt(iso: string | null | undefined): string | null {
  if (typeof iso !== 'string') return null;
  const time = Date.parse(iso);
  if (Number.isNaN(time)) return null;
  const text = new Date(time).toISOString();
  return `${text.slice(0, 10)} ${text.slice(11, 16)} UTC`;
}

export function feedbackView(
  feedback: RevisionFeedback,
  source: FeedbackSource,
  retrievedAt: string | null = null,
): FeedbackView {
  const text = KIND_TEXT[feedback.kind];
  const when = formatRetrievedAt(retrievedAt);
  const stale = source === 'DEVICE';
  const sourceLine = stale
    ? 'Saved on this device with the assignment. It may be out of date: refresh assignments when online.'
    : when === null
      ? 'From the server assignment list.'
      : `From the server assignment list at ${when}.`;
  const stateLine = `Revision ${feedback.reviewedRevision}: ${text.state} (final)`;
  const revisionLine =
    `This assignment is the next revision. Revision ${feedback.reviewedRevision} stays as it was ` +
    'reviewed; address the reason below here before you submit again.';
  return {
    kind: feedback.kind,
    title: text.title,
    stateLine,
    revisionLine,
    reason: feedback.reason,
    sourceLine,
    stale,
    accessibilityLabel: `${text.title}. ${stateLine}. Reason: ${feedback.reason}. ${sourceLine}`,
  };
}
