import { describe, expect, it, vi } from 'vitest';

import { fetchModelStatus, parseModelStatusPayload } from '@/lib/model-status';

import { jsonResponse } from './test-helpers';

const BASE_URL = 'http://localhost:8000';

const UNAVAILABLE_STATUS = {
  available: false,
  provider: 'unavailable',
  model: null,
  synthetic: false,
  reason: 'No trained model or verified inference endpoint is configured.',
};

const MOCK_STATUS = {
  available: true,
  provider: 'mock',
  model: 'mock-incident-triage-v1',
  synthetic: true,
  reason:
    'Deterministic synthetic mock provider enabled explicitly for local development; not real AI inference.',
};

describe('parseModelStatusPayload', () => {
  it('accepts unavailable and synthetic mock status payloads', () => {
    expect(parseModelStatusPayload(UNAVAILABLE_STATUS)).toEqual(UNAVAILABLE_STATUS);
    expect(parseModelStatusPayload(MOCK_STATUS)).toEqual(MOCK_STATUS);
  });

  it.each([
    { available: false, provider: 'unavailable', model: null },
    { available: false, provider: 'unavailable', model: null, synthetic: false },
    {
      available: false,
      provider: 'unavailable',
      model: null,
      synthetic: false,
      reason: null,
      extra: 'forbidden',
    },
  ])('rejects payloads that do not have exactly the backend response fields: %j', (payload) => {
    expect(parseModelStatusPayload(payload)).toBeNull();
  });

  it.each([
    null,
    [],
    'available',
    {},
    { available: 'true', provider: 'unavailable', model: null, synthetic: false, reason: null },
    { available: false, provider: '', model: null, synthetic: false, reason: null },
    { available: false, provider: 'x'.repeat(101), model: null, synthetic: false, reason: null },
    { available: false, provider: 'unavailable', model: 42, synthetic: false, reason: null },
    {
      available: false,
      provider: 'unavailable',
      model: 'm'.repeat(201),
      synthetic: false,
      reason: null,
    },
    { available: false, provider: 'unavailable', model: null, synthetic: 'false', reason: null },
    { available: false, provider: 'unavailable', model: null, synthetic: false, reason: 42 },
    {
      available: false,
      provider: 'unavailable',
      model: null,
      synthetic: false,
      reason: 'r'.repeat(501),
    },
  ])('rejects an invalid model status payload: %j', (payload) => {
    expect(parseModelStatusPayload(payload)).toBeNull();
  });
});

describe('fetchModelStatus', () => {
  it('fetches model status from the API', async () => {
    const fetchImpl: typeof fetch = async (input, init) => {
      expect(input).toBe(`${BASE_URL}/api/v1/model/status`);
      expect(init).toMatchObject({ method: 'GET', cache: 'no-store' });
      return jsonResponse(MOCK_STATUS, { requestId: 'model-request' });
    };

    await expect(fetchModelStatus(BASE_URL, { fetchImpl })).resolves.toEqual({
      state: 'loaded',
      status: MOCK_STATUS,
      requestId: 'model-request',
    });
  });

  it('reports the unavailable provider status without assuming mock is active', async () => {
    const fetchImpl = vi
      .fn<typeof fetch>()
      .mockResolvedValue(jsonResponse(UNAVAILABLE_STATUS, { requestId: 'unavailable-request' }));

    await expect(fetchModelStatus(BASE_URL, { fetchImpl })).resolves.toEqual({
      state: 'loaded',
      status: UNAVAILABLE_STATUS,
      requestId: 'unavailable-request',
    });
  });

  it('returns a network error when the endpoint cannot be reached', async () => {
    const fetchImpl: typeof fetch = async () => {
      throw new TypeError('fetch failed');
    };

    await expect(fetchModelStatus(BASE_URL, { fetchImpl })).resolves.toEqual({
      state: 'error',
      reason: 'network',
      requestId: null,
    });
  });

  it('returns an API error for an error response with its request ID', async () => {
    const fetchImpl = vi.fn<typeof fetch>().mockResolvedValue(
      jsonResponse(
        {
          error: {
            code: 'internal_error',
            message: 'Unexpected error.',
            request_id: 'model-error-id',
          },
        },
        { status: 500 },
      ),
    );

    await expect(fetchModelStatus(BASE_URL, { fetchImpl })).resolves.toEqual({
      state: 'error',
      reason: 'api',
      requestId: 'model-error-id',
    });
  });

  it('returns an unexpected response error for malformed successful payloads', async () => {
    const fetchImpl = vi
      .fn<typeof fetch>()
      .mockResolvedValue(jsonResponse({ provider: 'mock' }, { requestId: 'bad-model' }));

    await expect(fetchModelStatus(BASE_URL, { fetchImpl })).resolves.toEqual({
      state: 'error',
      reason: 'unexpected_response',
      requestId: 'bad-model',
    });
  });

  it('propagates abort errors so cancelled requests are ignored', async () => {
    const abortError = new Error('The operation was aborted.');
    abortError.name = 'AbortError';
    const fetchImpl: typeof fetch = async () => {
      throw abortError;
    };

    await expect(fetchModelStatus(BASE_URL, { fetchImpl })).rejects.toThrow(abortError);
  });
});
