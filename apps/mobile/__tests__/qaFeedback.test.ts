import {
  feedbackView,
  formatRetrievedAt,
  parseCachedQaFeedback,
  serializeQaFeedback,
  SUBMITTED_OUTCOME_NOTICE,
  toQaFeedback,
} from '../src/features/surveys/qaFeedback';

// The structured field as `GET /api/v1/surveys/assigned` returns it for a revision opened
// by an authoritative QA return (built from survey_qa_reviews, never from free text).
const SERVER_FEEDBACK = {
  status: 'QA_RETURNED',
  revision: 2,
  reason: 'Synthetic: corner 3 lacks an accuracy value; re-observe it.',
};

describe('PR2-M3 C-7 structured QA feedback', () => {
  it('maps a genuine QA return to its state, revision and reason', () => {
    expect(toQaFeedback(SERVER_FEEDBACK)).toEqual({
      status: 'QA_RETURNED',
      revision: 2,
      reason: 'Synthetic: corner 3 lacks an accuracy value; re-observe it.',
    });
  });

  it('never treats instruction text as a QA decision, even with the QA prefix', () => {
    for (const text of [
      'QA RETURNED (revision 2): Synthetic staff text, not a QA decision.',
      'North plot, start at the gate.',
    ]) {
      expect(toQaFeedback(text)).toBeNull();
    }
  });

  it('handles missing or malformed feedback safely (fail closed)', () => {
    for (const value of [
      undefined,
      null,
      {},
      [],
      { ...SERVER_FEEDBACK, status: 'QA_APPROVED' },
      { ...SERVER_FEEDBACK, status: 'CORRECTION_REQUESTED' },
      { ...SERVER_FEEDBACK, revision: 0 },
      { ...SERVER_FEEDBACK, revision: 1.5 },
      { ...SERVER_FEEDBACK, revision: '2' },
      { ...SERVER_FEEDBACK, reason: '   ' },
      { ...SERVER_FEEDBACK, reason: 'x'.repeat(2001) },
      { ...SERVER_FEEDBACK, reason: 7 },
    ]) {
      expect(toQaFeedback(value)).toBeNull();
    }
  });

  it('keeps only the three contract fields, dropping anything else the payload carries', () => {
    const mapped = toQaFeedback({
      ...SERVER_FEEDBACK,
      reviewerComment: 'internal',
      reviewedBySubject: 'reviewer-subject',
      reviewedAt: '2026-10-31T17:00:00Z',
      checks: { POINT_COUNT: 'PASS' },
    });
    expect(Object.keys(mapped ?? {}).sort()).toEqual(['reason', 'revision', 'status']);
  });

  it('round-trips through the device cache and refuses a corrupted cache entry', () => {
    const feedback = toQaFeedback(SERVER_FEEDBACK)!;
    expect(parseCachedQaFeedback(serializeQaFeedback(feedback))).toEqual(feedback);
    expect(parseCachedQaFeedback('{not json')).toBeNull();
    expect(parseCachedQaFeedback(JSON.stringify({ status: 'QA_RETURNED' }))).toBeNull();
    expect(parseCachedQaFeedback(null)).toBeNull();
  });
});

describe('PR2-M3 C-7 QA feedback display', () => {
  it('labels a QA return with its final state, revision and server source', () => {
    const view = feedbackView(toQaFeedback(SERVER_FEEDBACK)!, 'SERVER', '2026-10-31T17:05:30.561Z');
    expect(view.title).toBe('Returned by survey QA');
    expect(view.stateLine).toBe('Revision 2: QA_RETURNED (final)');
    expect(view.revisionLine).toBe(
      'This assignment is the next revision. Revision 2 stays as it was reviewed. ' +
        'Address the reason above before submitting a new revision.',
    );
    expect(view.reason).toBe('Synthetic: corner 3 lacks an accuracy value; re-observe it.');
    expect(view.sourceLine).toBe('From the server assignment list at 2026-10-31 17:05 UTC.');
    expect(view.stale).toBe(false);
    expect(view.accessibilityLabel).toContain('Returned by survey QA');
    expect(view.accessibilityLabel).toContain('Reason: Synthetic: corner 3');
  });

  it('relates submitted-screen feedback to the earlier revision, not to a resubmission', () => {
    const view = feedbackView(toQaFeedback(SERVER_FEEDBACK)!, 'DEVICE', null, 'SUBMITTED');
    expect(view.revisionLine).toBe(
      'This feedback relates to the revision you previously submitted (revision 2).',
    );
    expect(view.revisionLine).not.toMatch(/submit(ting)? (again|a new revision)/);
    expect(view.stateLine).toBe('Revision 2: QA_RETURNED (final)');
    expect(view.reason).toBe(SERVER_FEEDBACK.reason);
  });

  it('defaults to the open-revision wording', () => {
    const feedback = toQaFeedback(SERVER_FEEDBACK)!;
    expect(feedbackView(feedback, 'DEVICE').revisionLine).toBe(
      feedbackView(feedback, 'DEVICE', null, 'OPEN').revisionLine,
    );
  });

  it('marks a copy read from this device as possibly out of date', () => {
    const view = feedbackView(toQaFeedback(SERVER_FEEDBACK)!, 'DEVICE');
    expect(view.stale).toBe(true);
    expect(view.sourceLine).toMatch(/Saved on this device.*may be out of date/);
  });

  it('exposes only the shared reason: no reviewer comment, identity or decision controls', () => {
    const view = feedbackView(toQaFeedback(SERVER_FEEDBACK)!, 'SERVER');
    expect(Object.keys(view).sort()).toEqual(
      [
        'accessibilityLabel',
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
