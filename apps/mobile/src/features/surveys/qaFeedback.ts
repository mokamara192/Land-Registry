/**
 * PR2-M3 C-7: surveyor QA feedback (ADR-0022 C-7, L-9). Shared Android/iOS code (ADR-0001,
 * ADR-0011); no native module and no new dependency.
 *
 * Source of truth: the server. `GET /api/v1/surveys/assigned` returns `qaFeedback` on a
 * revision only when the database holds an authoritative QA return of its predecessor
 * (a RETURNED `survey_qa_reviews` row naming this revision as its successor). The field
 * carries the state, the returned revision and the reason shared with the surveyor;
 * reviewer identity, reviewer comments, review times and QA checks are never sent.
 *
 * Free-text assignment instructions are NEVER interpreted as a QA decision, whatever they
 * say: they are shown as ordinary instructions. This module only reads; it never
 * approves, returns or changes a survey.
 */

export interface QaFeedback {
  readonly status: 'QA_RETURNED';
  /** The revision QA returned. That revision is final and is never edited. */
  readonly revision: number;
  /** The reason as the reviewer entered it for the surveyor (at most 2,000 characters). */
  readonly reason: string;
}

/** Where the displayed copy came from: the latest server list, or this device's encrypted store. */
export type FeedbackSource = 'SERVER' | 'DEVICE';

/**
 * Where the panel is shown: on a revision still open for capture (list cards, field-capture
 * screen), or on a revision this device has already submitted (submitted screen).
 */
export type FeedbackContext = 'OPEN' | 'SUBMITTED';

export interface FeedbackView {
  readonly title: string;
  readonly stateLine: string;
  readonly revisionLine: string;
  readonly reason: string;
  readonly sourceLine: string;
  readonly stale: boolean;
  readonly accessibilityLabel: string;
}

const MAX_REASON = 2000;

export const SUBMITTED_OUTCOME_NOTICE =
  'Survey QA and registry decisions are not sent to this device. If this revision is returned, ' +
  'the next revision appears in My surveys with the reason. An approval is not shown here.';

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

/**
 * Map the server's `qaFeedback` field (or a cached copy of it) field by field; anything
 * absent, malformed or of another state is "no QA feedback" (fail closed).
 */
export function toQaFeedback(value: unknown): QaFeedback | null {
  if (!isRecord(value)) return null;
  const { status, revision, reason } = value;
  if (status !== 'QA_RETURNED') return null;
  if (typeof revision !== 'number' || !Number.isInteger(revision) || revision < 1) return null;
  if (typeof reason !== 'string') return null;
  const text = reason.trim();
  if (text.length === 0 || text.length > MAX_REASON) return null;
  return { status, revision, reason: text };
}

/** Cache form stored in the encrypted `sync_meta` table; read back through `toQaFeedback`. */
export function serializeQaFeedback(feedback: QaFeedback): string {
  return JSON.stringify({
    status: feedback.status,
    revision: feedback.revision,
    reason: feedback.reason,
  });
}

export function parseCachedQaFeedback(raw: string | null | undefined): QaFeedback | null {
  if (typeof raw !== 'string') return null;
  try {
    return toQaFeedback(JSON.parse(raw));
  } catch {
    return null;
  }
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
  feedback: QaFeedback,
  source: FeedbackSource,
  retrievedAt: string | null = null,
  context: FeedbackContext = 'OPEN',
): FeedbackView {
  const title = 'Returned by survey QA';
  const when = formatRetrievedAt(retrievedAt);
  const stale = source === 'DEVICE';
  const sourceLine = stale
    ? 'Saved on this device with the assignment. It may be out of date: refresh assignments when online.'
    : when === null
      ? 'From the server assignment list.'
      : `From the server assignment list at ${when}.`;
  const stateLine = `Revision ${feedback.revision}: ${feedback.status} (final)`;
  const revisionLine =
    context === 'SUBMITTED'
      ? `This feedback relates to the revision you previously submitted (revision ${feedback.revision}).`
      : `This assignment is the next revision. Revision ${feedback.revision} stays as it was ` +
        'reviewed. Address the reason above before submitting a new revision.';
  return {
    title,
    stateLine,
    revisionLine,
    reason: feedback.reason,
    sourceLine,
    stale,
    accessibilityLabel: `${title}. ${stateLine}. Reason: ${feedback.reason}. ${sourceLine}`,
  };
}
