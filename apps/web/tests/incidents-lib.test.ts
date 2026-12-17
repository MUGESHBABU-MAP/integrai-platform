import { describe, expect, it, vi } from 'vitest';

import {
  createIncident,
  fetchIncident,
  fetchIncidents,
  formatIncidentTimestamp,
  parseIncident,
  parseIncidentListPayload,
  parseTriageState,
  toIncidentPayload,
  validateIncidentForm,
} from '@/lib/incidents';
import type { IncidentCreateInput, IncidentFormValues } from '@/lib/incidents';

import { jsonResponse } from './test-helpers';
import {
  BASE_INCIDENT,
  COMPLETED_TRIAGE,
  makeIncident,
  UNAVAILABLE_TRIAGE,
} from './incident-fixtures';

const BASE_URL = 'http://localhost:8000';

const VALID_FORM: IncidentFormValues = {
  title: '  Checkout API latency spike  ',
  description: '  p99 latency rose after the latest deployment and requests are timing out.  ',
  category: '  Performance / Latency  ',
  severity: 'CRITICAL',
  service: '  checkout-api  ',
  environment: '   ',
};

const VALID_INPUT: IncidentCreateInput = {
  title: 'Checkout API latency spike',
  description: 'p99 latency rose after the latest deployment and requests are timing out.',
  category: 'Performance / Latency',
  severity: 'CRITICAL',
  service: 'checkout-api',
  environment: null,
};

describe('incident runtime parsers', () => {
  it('parses unavailable and completed incidents', () => {
    expect(parseIncident(BASE_INCIDENT)).toEqual(BASE_INCIDENT);
    const completed = makeIncident({ triage: COMPLETED_TRIAGE });
    expect(parseIncident(completed)).toEqual(completed);
  });

  it.each([
    null,
    [],
    'incident',
    { ...BASE_INCIDENT, id: '' },
    { ...BASE_INCIDENT, title: '   ' },
    { ...BASE_INCIDENT, severity: 'SEVERE' },
    { ...BASE_INCIDENT, status: 'closed' },
    { ...BASE_INCIDENT, created_at: 'not-a-date' },
    { ...BASE_INCIDENT, service: 42 },
    { ...BASE_INCIDENT, environment: 42 },
    { ...BASE_INCIDENT, triage: null },
    { ...BASE_INCIDENT, tenant_id: 'should-not-be-required' },
  ])('rejects invalid incident payload: %j', (payload) => {
    if (payload && typeof payload === 'object' && 'tenant_id' in payload) {
      // Unknown extra response fields do not make a valid incident invalid.
      expect(parseIncident(payload)).not.toBeNull();
      return;
    }
    expect(parseIncident(payload)).toBeNull();
  });

  it('rejects inconsistent triage states', () => {
    expect(parseTriageState({ ...COMPLETED_TRIAGE, model: null })).toBeNull();
    expect(parseTriageState({ ...COMPLETED_TRIAGE, result: null })).toBeNull();
    expect(parseTriageState({ ...UNAVAILABLE_TRIAGE, result: COMPLETED_TRIAGE.result })).toBeNull();
    expect(parseTriageState({ ...UNAVAILABLE_TRIAGE, status: 'pending' })).toBeNull();
    expect(parseTriageState({ ...UNAVAILABLE_TRIAGE, provider: '' })).toBeNull();
    expect(
      parseTriageState({
        ...COMPLETED_TRIAGE,
        result: {
          ...COMPLETED_TRIAGE.result,
          probable_root_causes: [{ cause: 'x', evidence: 'y', confidence: 'CERTAIN' }],
        },
      }),
    ).toBeNull();
    expect(
      parseTriageState({
        ...COMPLETED_TRIAGE,
        result: { ...COMPLETED_TRIAGE.result, diagnostic_steps: ['valid', 3] },
      }),
    ).toBeNull();
  });

  it('parses incident lists and rejects malformed totals or items', () => {
    expect(parseIncidentListPayload({ items: [BASE_INCIDENT], total: 1 })).toEqual({
      items: [BASE_INCIDENT],
      total: 1,
    });
    expect(parseIncidentListPayload({ items: [], total: 0 })).toEqual({ items: [], total: 0 });
    expect(parseIncidentListPayload({ items: [], total: -1 })).toBeNull();
    expect(parseIncidentListPayload({ items: [], total: 1.5 })).toBeNull();
    expect(parseIncidentListPayload({ items: [{}], total: 1 })).toBeNull();
    expect(parseIncidentListPayload(null)).toBeNull();
  });
});

describe('incident form validation', () => {
  it('accepts a valid form and prepares a trimmed payload', () => {
    expect(validateIncidentForm(VALID_FORM)).toEqual({});
    expect(toIncidentPayload(VALID_FORM)).toEqual(VALID_INPUT);
  });

  it('reports all missing required fields without building a payload', () => {
    const errors = validateIncidentForm({
      title: ' ',
      description: '',
      category: '',
      severity: 'INVALID',
      service: 'x'.repeat(121),
      environment: 'y'.repeat(121),
    });

    expect(errors).toEqual({
      title: 'Enter an incident title.',
      description: 'Describe what happened and what evidence is available.',
      category: 'Enter an incident category.',
      severity: 'Choose a valid severity.',
      service: 'Keep the service name to 120 characters or fewer.',
      environment: 'Keep the environment to 120 characters or fewer.',
    });
    expect(
      toIncidentPayload({
        title: ' ',
        description: '',
        category: '',
        severity: 'HIGH',
        service: '',
        environment: '',
      }),
    ).toBeNull();
  });

  it('reports minimum and maximum length errors', () => {
    const errors = validateIncidentForm({
      ...VALID_FORM,
      title: 'ab',
      description: 'too short',
      category: 'x',
    });

    expect(errors.title).toContain('at least 3');
    expect(errors.description).toContain('at least 10');
    expect(errors.category).toContain('at least 2');
    expect(validateIncidentForm({ ...VALID_FORM, title: 'x'.repeat(161) }).title).toContain('160');
    expect(
      validateIncidentForm({ ...VALID_FORM, description: 'x'.repeat(10001) }).description,
    ).toContain('10,000');
    expect(validateIncidentForm({ ...VALID_FORM, category: 'x'.repeat(101) }).category).toContain(
      '100',
    );
  });

  it('formats timestamps in UTC with a safe fallback', () => {
    expect(formatIncidentTimestamp('2026-12-17T10:15:00Z')).toContain('Dec 17, 2026');
    expect(formatIncidentTimestamp('2026-12-17T10:15:00Z')).toContain('UTC');
    expect(formatIncidentTimestamp('not-a-date')).toBe('not-a-date');
  });
});

describe('incident API helpers', () => {
  it('fetches the incident list', async () => {
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValue(
        jsonResponse({ items: [BASE_INCIDENT], total: 1 }, { requestId: 'list-id' }),
      );
    vi.stubGlobal('fetch', fetchMock);

    const result = await fetchIncidents(BASE_URL);

    expect(result).toEqual({ ok: true, items: [BASE_INCIDENT], total: 1 });
    expect(fetchMock).toHaveBeenCalledWith(
      `${BASE_URL}/api/v1/incidents`,
      expect.objectContaining({ method: 'GET', cache: 'no-store' }),
    );
  });

  it('maps network and unexpected list responses to failures', async () => {
    const networkFetch = vi.fn<typeof fetch>().mockRejectedValue(new TypeError('fetch failed'));
    await expect(fetchIncidents(BASE_URL, { fetchImpl: networkFetch })).resolves.toMatchObject({
      ok: false,
      kind: 'network',
      requestId: null,
    });

    const badPayloadFetch = vi
      .fn<typeof fetch>()
      .mockResolvedValue(jsonResponse({ items: 'nope' }, { requestId: 'bad-list' }));
    await expect(fetchIncidents(BASE_URL, { fetchImpl: badPayloadFetch })).resolves.toMatchObject({
      ok: false,
      kind: 'unexpected_response',
      message: 'The API returned an unexpected incidents payload.',
      requestId: 'bad-list',
    });
  });

  it('fetches incident details and maps 404 to not_found', async () => {
    const foundFetch = vi
      .fn<typeof fetch>()
      .mockResolvedValue(jsonResponse(BASE_INCIDENT, { requestId: 'detail-id' }));
    await expect(
      fetchIncident(BASE_URL, 'incident/with space', { fetchImpl: foundFetch }),
    ).resolves.toEqual({ ok: true, incident: BASE_INCIDENT });
    expect(foundFetch).toHaveBeenCalledWith(
      `${BASE_URL}/api/v1/incidents/incident%2Fwith%20space`,
      expect.objectContaining({ method: 'GET' }),
    );

    const missingFetch = vi.fn<typeof fetch>().mockResolvedValue(
      jsonResponse(
        {
          error: {
            code: 'not_found',
            message: 'Incident not found.',
            request_id: 'missing-id',
          },
        },
        { status: 404 },
      ),
    );
    await expect(
      fetchIncident(BASE_URL, 'missing', { fetchImpl: missingFetch }),
    ).resolves.toMatchObject({
      ok: false,
      kind: 'not_found',
      requestId: 'missing-id',
    });
  });

  it('returns unexpected_response when a successful detail response has an invalid payload', async () => {
    const fetchImpl = vi
      .fn<typeof fetch>()
      .mockResolvedValue(jsonResponse({ id: 'incident-123' }, { requestId: 'bad-detail' }));

    await expect(fetchIncident(BASE_URL, 'incident-123', { fetchImpl })).resolves.toMatchObject({
      ok: false,
      kind: 'unexpected_response',
      message: 'The API returned an unexpected incident payload.',
      requestId: 'bad-detail',
    });
  });

  it('creates an incident with a JSON POST body', async () => {
    const created = makeIncident({
      severity: 'CRITICAL',
      environment: null,
      triage: COMPLETED_TRIAGE,
    });
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValue(jsonResponse(created, { status: 201, requestId: 'created-id' }));
    vi.stubGlobal('fetch', fetchMock);

    const result = await createIncident(BASE_URL, VALID_INPUT);

    expect(result).toEqual({ ok: true, incident: created });
    expect(fetchMock).toHaveBeenCalledWith(
      `${BASE_URL}/api/v1/incidents`,
      expect.objectContaining({
        method: 'POST',
        headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
        body: JSON.stringify(VALID_INPUT),
      }),
    );
  });

  it('maps validation field errors from a 422 response', async () => {
    const fetchImpl = vi.fn<typeof fetch>().mockResolvedValue(
      jsonResponse(
        {
          error: {
            code: 'validation_error',
            message: 'Request validation failed.',
            request_id: 'validation-id',
            details: [
              {
                location: ['body', 'title'],
                message: 'String should have at least 3 characters',
                type: 'string_too_short',
              },
              { location: ['body', 'unknown_field'], message: 'ignored', type: 'extra_forbidden' },
            ],
          },
        },
        { status: 422, requestId: 'validation-id' },
      ),
    );

    const result = await createIncident(BASE_URL, VALID_INPUT, { fetchImpl });

    expect(result).toMatchObject({
      ok: false,
      kind: 'validation',
      message: 'Check the highlighted fields and try again.',
      requestId: 'validation-id',
      fieldErrors: { title: 'String should have at least 3 characters' },
    });
  });

  it.each([
    [503, 'unavailable', 'The incident service is temporarily unavailable. Please try again.'],
    [500, 'server', 'The incident service returned an error. Please try again.'],
    [400, 'unexpected_response', 'The incident request could not be completed.'],
  ])('maps HTTP %i failures safely', async (status, kind, message) => {
    const fetchImpl = vi
      .fn<typeof fetch>()
      .mockResolvedValue(
        jsonResponse(
          { error: { code: 'x', message: 'internal detail', request_id: 'req-id' } },
          { status },
        ),
      );

    const result = await createIncident(BASE_URL, VALID_INPUT, { fetchImpl });

    expect(result).toMatchObject({ ok: false, kind, message, requestId: 'req-id' });
  });

  it('rethrows abort errors so cancelled requests are ignored', async () => {
    const abortError = new Error('The operation was aborted.');
    abortError.name = 'AbortError';
    const fetchImpl: typeof fetch = async () => {
      throw abortError;
    };

    await expect(fetchIncidents(BASE_URL, { fetchImpl })).rejects.toThrow(abortError);
  });
});
