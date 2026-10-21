import { fetchJson, getReadiness } from '../src/services/apiClient';

/**
 * Platform-independent tests for the shared API client (ADR-0011 constraint 6).
 *
 * These run without a device or simulator, which is how iOS correctness is
 * argued at PR1-M1 while Android is the hands-on validation platform. They are
 * not a substitute for the iOS device smoke test.
 */

/** A genuine fetch `Response` (Node global), so no partial-object cast is needed. */
function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

/** A typed fetch double; assignable to `typeof fetch` without a cast. */
type FetchMock = jest.Mock<Promise<Response>, Parameters<typeof fetch>>;

function fetchReturning(body: unknown, status = 200): FetchMock {
  return jest.fn<Promise<Response>, Parameters<typeof fetch>>(async () =>
    jsonResponse(body, status),
  );
}

function fetchThrowing(error: Error): FetchMock {
  return jest.fn<Promise<Response>, Parameters<typeof fetch>>(async () => {
    throw error;
  });
}

const validReadiness = {
  status: 'ready',
  service: 'sl-dlrbvp-api',
  version: '0.1.0',
  environment: 'prototype',
  prototype: true,
  checkedAt: '2026-10-08T12:00:00+00:00',
  totalLatencyMs: 42.5,
  checks: [
    {
      name: 'database',
      status: 'up',
      latencyMs: 8.1,
      required: true,
      detail: 'PostGIS 3.5.0; 2/2 required SRIDs present.',
    },
  ],
};

describe('fetchJson', () => {
  it('returns parsed data on success', async () => {
    const result = await fetchJson('/health', 1000, fetchReturning({ hello: 'world' }));
    expect(result).toEqual({ ok: true, data: { hello: 'world' } });
  });

  it('treats 503 as data, not as a transport failure', async () => {
    // A not-ready readiness response names the failing dependency, so the body
    // matters more than the status code.
    const result = await fetchJson(
      '/health/ready',
      1000,
      fetchReturning({ status: 'not_ready' }, 503),
    );
    expect(result.ok).toBe(true);
  });

  it('reports other error statuses as failures', async () => {
    const result = await fetchJson('/health', 1000, fetchReturning({ error: {} }, 500));
    expect(result).toEqual({ ok: false, error: 'API responded 500.' });
  });

  it('reports an unreachable API without leaking the underlying error', async () => {
    const fake = fetchThrowing(new Error('connect ECONNREFUSED 10.0.2.2:8000'));
    const result = await fetchJson('/health', 1000, fake);
    expect(result).toEqual({ ok: false, error: 'API unreachable.' });
  });

  it('reports a timeout distinctly from an unreachable host', async () => {
    const abortError = new Error('aborted');
    abortError.name = 'AbortError';
    const result = await fetchJson('/health', 250, fetchThrowing(abortError));
    expect(result).toEqual({ ok: false, error: 'No response within 250 ms.' });
  });
});

describe('getReadiness', () => {
  it('accepts a well-formed readiness payload', async () => {
    const result = await getReadiness(fetchReturning(validReadiness));
    expect(result.ok).toBe(true);
    if (result.ok) {
      expect(result.data.checks[0]?.name).toBe('database');
    }
  });

  it('rejects a malformed payload instead of rendering a blank panel', async () => {
    const result = await getReadiness(fetchReturning({ status: 'ready' }));
    expect(result).toEqual({
      ok: false,
      error: 'API returned an unexpected readiness payload.',
    });
  });

  it('rejects a payload that does not declare prototype status', async () => {
    const result = await getReadiness(fetchReturning({ ...validReadiness, prototype: false }));
    expect(result.ok).toBe(false);
  });
});
