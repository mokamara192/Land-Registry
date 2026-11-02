import type { ReactElement, ReactNode } from 'react';

import { feedbackView, toQaFeedback } from '../src/features/surveys/qaFeedback';
import { QaFeedbackPanel } from '../src/screens/surveyor/QaFeedbackPanel';

/**
 * The panel is a hook-free function component, so calling it returns its element tree
 * without a renderer (the app has no component-render dependency, and C-7 adds none).
 * This checks what the panel outputs; it is not an on-device rendering test.
 */
function texts(node: ReactNode): string[] {
  if (typeof node === 'string' || typeof node === 'number') return [String(node)];
  if (Array.isArray(node)) return node.flatMap(texts);
  if (node !== null && typeof node === 'object' && 'props' in node) {
    return texts((node as ReactElement<{ children?: ReactNode }>).props.children);
  }
  return [];
}

const feedback = toQaFeedback({
  status: 'QA_RETURNED',
  revision: 3,
  reason: 'Synthetic: re-observe corner 1.',
})!;

describe('PR2-M3 C-7 QA feedback panel output', () => {
  it('shows the title, final state, reason, revision and source as text', () => {
    const element = QaFeedbackPanel({
      view: feedbackView(feedback, 'SERVER', '2026-10-31T10:00:00Z'),
    });
    expect(texts(element)).toEqual([
      'Returned by survey QA',
      'Revision 3: QA_RETURNED (final)',
      'Reason',
      'Synthetic: re-observe corner 1.',
      'This assignment is the next revision. Revision 3 stays as it was reviewed. ' +
        'Address the reason above before submitting a new revision.',
      'From the server assignment list at 2026-10-31 10:00 UTC.',
    ]);
  });

  it('on the submitted screen, relates the feedback to the earlier revision', () => {
    const element = QaFeedbackPanel({
      view: feedbackView(feedback, 'DEVICE', null, 'SUBMITTED'),
      standalone: true,
    });
    const shown = texts(element);
    expect(shown).toContain(
      'This feedback relates to the revision you previously submitted (revision 3).',
    );
    expect(shown.join(' ')).not.toMatch(/before submitting/);
    expect(shown).toContain('Synthetic: re-observe corner 1.');
  });

  it('is one accessibility element only when standalone, and labels stale device copies', () => {
    const inCard = QaFeedbackPanel({ view: feedbackView(feedback, 'SERVER') }) as ReactElement<{
      accessible?: boolean;
      accessibilityLabel?: string;
    }>;
    expect(inCard.props.accessible).toBe(false);
    expect(inCard.props.accessibilityLabel).toBeUndefined();
    const standalone = QaFeedbackPanel({
      view: feedbackView(feedback, 'DEVICE'),
      standalone: true,
    }) as ReactElement<{
      accessible?: boolean;
      accessibilityLabel?: string;
    }>;
    expect(standalone.props.accessible).toBe(true);
    expect(standalone.props.accessibilityLabel).toMatch(
      /Returned by survey QA.*may be out of date/,
    );
    expect(texts(standalone)).toContain(
      'Saved on this device with the assignment. It may be out of date: refresh assignments when online.',
    );
  });
});
