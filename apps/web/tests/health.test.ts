import { describe, expect, it } from 'vitest';

import { fetchReadiness, parseReadinessPayload } from '@/lib/health';

import { jsonResponse } from './test-helpers';

const BASE_URL = 'http://localhost:8000';

describe('parseReadinessPayload', () => {
  it('accepts a valid ready payload', () => {
    expect(parseReadinessPayload({ status: 'ready', checks: { mongodb: 'ok' } })).toEqual({
      status: 'ready',
      checks: { mongodb: 'ok' },
    });
  });

  it.each([
    null,
    'ready',
    {},
    { status: 'unknown', checks: { mongodb: 'ok' } },
    { status: 'ready', checks: { mongodb: 'maybe' } },
    { status: 'ready', checks: null },
  ])('rejects an invalid payload: %j', (payload) => {
    expect(parseReadinessPayload(payload)).toBeNull();
  });
});

describe('fetchReadiness', () => {
  it('returns ready with the request ID when the API and MongoDB are healthy', async () => {
    const fetchImpl: typeof fetch = async (input) => {
      expect(input).toBe(`${BASE_URL}/health/ready`);
      return jsonResponse(
        { status: 'ready', checks: { mongodb: 'ok' } },
        { requestId: 'request-ready' },
      );
    };

    await expect(fetchReadiness(BASE_URL, { fetchImpl })).resolves.toEqual({
      state: 'ready',
      requestId: 'request-ready',
    });
  });

  it('returns degraded for a 503 not-ready response', async () => {
    const fetchImpl: typeof fetch = async () =>
      jsonResponse(
        { status: 'not_ready', checks: { mongodb: 'unavailable' } },
        { status: 503, requestId: 'request-degraded' },
      );

    await expect(fetchReadiness(BASE_URL, { fetchImpl })).resolves.toEqual({
      state: 'degraded',
      requestId: 'request-degraded',
    });
  });

  it('returns unavailable with a network reason when fetch fails', async () => {
    const fetchImpl: typeof fetch = async () => {
      throw new TypeError('fetch failed');
    };

    await expect(fetchReadiness(BASE_URL, { fetchImpl })).resolves.toEqual({
      state: 'unavailable',
      requestId: null,
      reason: 'network',
    });
  });

  it('returns unavailable for malformed or unexpected responses', async () => {
    const body = new Response('<html>bad gateway</html>', {
      status: 502,
      headers: { 'content-type': 'text/html' },
    });
    const fetchImpl: typeof fetch = async () => body;

    await expect(fetchReadiness(BASE_URL, { fetchImpl })).resolves.toEqual({
      state: 'unavailable',
      requestId: null,
      reason: 'unexpected_response',
    });
  });

  it('propagates abort errors so cancelled requests can be ignored', async () => {
    const abortError = new Error('The operation was aborted.');
    abortError.name = 'AbortError';
    const fetchImpl: typeof fetch = async () => {
      throw abortError;
    };

    await expect(fetchReadiness(BASE_URL, { fetchImpl })).rejects.toThrow(abortError);
  });
});
