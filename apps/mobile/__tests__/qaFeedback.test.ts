import {
  feedbackView,
  formatRetrievedAt,
  parseRevisionFeedback,
  SUBMITTED_OUTCOME_NOTICE,
} from '../src/features/surveys/qaFeedback';

// Exactly the text the API writes into the next revision's assignmentInstructions
// (services/survey_qa.py for a QA return; services/review.py for a registry correction).
const QA_TEXT =
  'QA RETURNED (revision 2): Synthetic: corner 3 lacks an accuracy value; re-observe it.';
const CORRECTION_TEXT = 'CORRECTION REQUESTED (revision 1): Synthetic: re-walk the north boundary.';

describe('PR2-M3 C-7 QA feedback parsing', () => {
  it('reads a QA return with the revision it applies to and the shared reason', () => {
    expect(parseRevisionFeedback(QA_TEXT)).toEqual({
      kind: 'QA_RETURNED',
      reviewedRevision: 2,
      reason: 'Synthetic: corner 3 lacks an accuracy value; re-observe it.',
    });
  });

  it('distinguishes a registry correction request from a QA return', () => {
    expect(parseRevisionFeedback(CORRECTION_TEXT)).toEqual({
      kind: 'CORRECTION_REQUESTED',
      reviewedRevision: 1,
      reason: 'Synthetic: re-walk the north boundary.',
    });
  });

  it('keeps a multi-line reason intact and trims only the ends', () => {
    const parsed = parseRevisionFeedback('QA RETURNED (revision 3):  Line one.\nLine two.  ');
    expect(parsed?.reason).toBe('Line one.\nLine two.');
    expect(parsed?.reviewedRevision).toBe(3);
  });

  it('treats ordinary or malformed instructions as not feedback', () => {
    for (const text of [
      null,
      undefined,
      '',
      'North plot, start at the gate.',
      'QA RETURNED (revision 2):   ',
      'QA RETURNED (revision 0): reason',
      'QA RETURNED (revision two): reason',
      'qa returned (revision 2): reason',
      'Note: QA RETURNED (revision 2): reason',
      'QA APPROVED (revision 2): looks fine',
    ]) {
      expect(parseRevisionFeedback(text)).toBeNull();
    }
  });
});

describe('PR2-M3 C-7 QA feedback display', () => {
  it('labels a QA return with its final state, revision and server source', () => {
    const view = feedbackView(
      parseRevisionFeedback(QA_TEXT)!,
      'SERVER',
      '2026-10-31T17:05:30.561Z',
    );
    expect(view.title).toBe('Returned by survey QA');
    expect(view.stateLine).toBe('Revision 2: QA_RETURNED (final)');
    expect(view.revisionLine).toMatch(/next revision\. Revision 2 stays as it was reviewed/);
    expect(view.reason).toBe('Synthetic: corner 3 lacks an accuracy value; re-observe it.');
    expect(view.sourceLine).toBe('From the server assignment list at 2026-10-31 17:05 UTC.');
    expect(view.stale).toBe(false);
    expect(view.accessibilityLabel).toContain('Returned by survey QA');
    expect(view.accessibilityLabel).toContain('Reason: Synthetic: corner 3');
  });

  it('marks a copy read from this device as possibly out of date', () => {
    const view = feedbackView(parseRevisionFeedback(CORRECTION_TEXT)!, 'DEVICE');
    expect(view.title).toBe('Correction requested by the registry');
    expect(view.stateLine).toBe('Revision 1: CORRECTION_REQUESTED (final)');
    expect(view.stale).toBe(true);
    expect(view.sourceLine).toMatch(/Saved on this device.*may be out of date/);
  });

  it('exposes only the shared reason: no reviewer comment, identity or decision controls', () => {
    const view = feedbackView(parseRevisionFeedback(QA_TEXT)!, 'SERVER');
    expect(Object.keys(view).sort()).toEqual(
      [
        'accessibilityLabel',
        'kind',
        'reason',
        'revisionLine',
        'sourceLine',
        'stale',
        'stateLine',
        'title',
      ].sort(),
    );
    expect(view.sourceLine).toBe('From the server assignment list.');
  });

  it('formats a retrieval time and refuses non-dates', () => {
    expect(formatRetrievedAt('2026-01-02T03:04:59.000Z')).toBe('2026-01-02 03:04 UTC');
    expect(formatRetrievedAt('not a date')).toBeNull();
    expect(formatRetrievedAt(null)).toBeNull();
  });

  it('says plainly that QA outcomes of a submitted revision are not sent to the device', () => {
    expect(SUBMITTED_OUTCOME_NOTICE).toMatch(/not sent to this device/);
    expect(SUBMITTED_OUTCOME_NOTICE).toMatch(/An approval is not shown here/);
  });
});
