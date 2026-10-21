import { STATUS_LABEL, isStatusKey } from '../src/theme';

describe('status presentation', () => {
  it('recognises every status the API can report', () => {
    for (const status of ['up', 'degraded', 'down', 'skipped']) {
      expect(isStatusKey(status)).toBe(true);
    }
  });

  it('rejects an unknown status', () => {
    expect(isStatusKey('exploded')).toBe(false);
  });

  it('gives every status a text label, so colour is never the only signal', () => {
    for (const status of ['up', 'degraded', 'down', 'skipped'] as const) {
      expect(STATUS_LABEL[status].length).toBeGreaterThan(0);
    }
  });
});
