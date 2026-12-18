import { describe, expect, it, vi } from 'vitest';

import {
  createIncident,
  fetchIncident,
  fetchIncidents,
  formatIncidentTimestamp,
  parseIncident,
  parseIncidentListPayload,
  parseTriageResult,
  parseTriageState,
  retriageIncident,
  toIncidentPayload,
  validateIncidentForm,
} from '@/lib/incidents';
import type { IncidentCreateInput, IncidentFormValues } from '@/lib/incidents';

import { jsonResponse } from './test-helpers';
import {
  BASE_INCIDENT,
  COMPLETED_TRIAGE,
  makeIncident,
  SYNTHETIC_COMPLETED_TRIAGE,
  UNAVAILABLE_TRIAGE,
} from './incident-fixtures';

const BASE_URL = 'http://localhost:8000';
const RAW_LOGS = '2026-12-17T09:00:00Z ERROR message processing failed\nERROR retry scheduled';

const VALID_FORM: IncidentFormValues = {
  title: '  Checkout API latency spike  ',
  description: '  p99 latency rose after the latest deployment and requests are timing out.  ',
  category: '  Performance / Latency  ',
  severity: 'CRITICAL',
  service: '  checkout-api  ',
  environment: '   ',
  raw_logs: `  ${RAW_LOGS}  `,
};

const VALID_INPUT: IncidentCreateInput = {
  title: 'Checkout API latency spike',
  description: 'p99 latency rose after the latest deployment and requests are timing out.',
  category: 'Performance / Latency',
  severity: 'CRITICAL',
  service: 'checkout-api',
  environment: null,
  raw_logs: RAW_LOGS,
};

describe('incident runtime parsers', () => {
  it('parses unavailable and completed incidents', () => {
    expect(parseIncident(BASE_INCIDENT)).toEqual(BASE_INCIDENT);
    const completed = makeIncident({ triage: COMPLETED_TRIAGE });
    expect(parseIncident(completed)).toEqual(completed);
    const synthetic = makeIncident({ triage: SYNTHETIC_COMPLETED_TRIAGE });
    expect(parseIncident(synthetic)).toEqual(synthetic);
    const withRawLogs = makeIncident({ raw_logs: RAW_LOGS });
    expect(parseIncident(withRawLogs)).toEqual(withRawLogs);
  });

  it('parses all nine triage result fields including escalation_required', () => {
    expect(parseTriageResult(COMPLETED_TRIAGE.result)).toEqual(COMPLETED_TRIAGE.result);
    expect(parseTriageResult(SYNTHETIC_COMPLETED_TRIAGE.result)).toEqual(
      SYNTHETIC_COMPLETED_TRIAGE.result,
    );
    expect(
      parseTriageResult({
        ...COMPLETED_TRIAGE.result,
        incident_category: '',
      }),
    ).toBeNull();
    expect(parseTriageResult({ ...COMPLETED_TRIAGE.result, severity: 'SEVERE' })).toBeNull();
    expect(parseTriageResult({ ...COMPLETED_TRIAGE.result, summary: '   ' })).toBeNull();
    expect(
      parseTriageResult({ ...COMPLETED_TRIAGE.result, escalation_required: 'false' }),
    ).toBeNull();
  });

  it('requires exact synthetic triage metadata aligned with backend validation', () => {
    expect(parseTriageState(SYNTHETIC_COMPLETED_TRIAGE)).toEqual(SYNTHETIC_COMPLETED_TRIAGE);
    expect(parseTriageState(COMPLETED_TRIAGE)).toEqual(COMPLETED_TRIAGE);
    expect(parseTriageState({ ...COMPLETED_TRIAGE, synthetic: undefined })).toBeNull();
    expect(parseTriageState({ ...UNAVAILABLE_TRIAGE, synthetic: 'true' })).toBeNull();
    expect(parseTriageState({ ...UNAVAILABLE_TRIAGE, extra: 'forbidden' })).toBeNull();
    expect(parseTriageState({ ...UNAVAILABLE_TRIAGE, provider: 'p'.repeat(4001) })).toBeNull();
    expect(parseTriageState({ ...UNAVAILABLE_TRIAGE, model: 'm'.repeat(201) })).toBeNull();
    expect(parseTriageState({ ...UNAVAILABLE_TRIAGE, reason: 'r'.repeat(501) })).toBeNull();
  });

  it('enforces backend TriageResult list bounds, exact fields and text limits', () => {
    const result = COMPLETED_TRIAGE.result;
    const rootCause = result.probable_root_causes[0];

    expect(parseTriageResult({ ...result, extra: 'forbidden' })).toBeNull();
    expect(
      parseTriageResult({
        ...result,
        probable_root_causes: [{ ...rootCause, extra: 'forbidden' }],
      }),
    ).toBeNull();
    expect(parseTriageResult({ ...result, probable_root_causes: [] })).toBeNull();
    expect(
      parseTriageResult({
        ...result,
        probable_root_causes: Array.from({ length: 21 }, () => rootCause),
      }),
    ).toBeNull();
    expect(parseTriageResult({ ...result, diagnostic_steps: [] })).toBeNull();
    expect(
      parseTriageResult({
        ...result,
        diagnostic_steps: Array.from({ length: 51 }, () => 'step'),
      }),
    ).toBeNull();
    expect(parseTriageResult({ ...result, recommended_actions: [] })).toBeNull();
    expect(parseTriageResult({ ...result, missing_information: [] })).toBeNull();
    expect(parseTriageResult({ ...result, uncertainty_notes: [] })).toBeNull();
    expect(parseTriageResult({ ...result, summary: 's'.repeat(4001) })).toBeNull();
    expect(
      parseTriageResult({
        ...result,
        probable_root_causes: [{ ...rootCause, evidence: 'e'.repeat(4001) }],
      }),
    ).toBeNull();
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
    { ...BASE_INCIDENT, raw_logs: 42 },
    { ...BASE_INCIDENT, triage: null },
    { ...BASE_INCIDENT, tenant_id: 'should-not-be-required' },
    { ...BASE_INCIDENT, title: 't'.repeat(161) },
    { ...BASE_INCIDENT, description: 'd'.repeat(10001) },
    { ...BASE_INCIDENT, category: 'c'.repeat(101) },
    { ...BASE_INCIDENT, service: 's'.repeat(121) },
    { ...BASE_INCIDENT, environment: 'e'.repeat(121) },
    { ...BASE_INCIDENT, raw_logs: 'l'.repeat(20001) },
  ])('rejects invalid incident payload: %j', (payload) => {
    expect(parseIncident(payload)).toBeNull();
  });

  it('rejects incident payloads missing backend response fields', () => {
    for (const key of Object.keys(BASE_INCIDENT) as (keyof typeof BASE_INCIDENT)[]) {
      const payload = { ...BASE_INCIDENT };
      delete payload[key];
      expect(parseIncident(payload)).toBeNull();
    }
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
    expect(
      parseTriageState({
        ...COMPLETED_TRIAGE,
        result: { ...COMPLETED_TRIAGE.result, incident_category: undefined },
      }),
    ).toBeNull();
    expect(
      parseTriageState({
        ...COMPLETED_TRIAGE,
        result: { ...COMPLETED_TRIAGE.result, escalation_required: 1 },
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
    expect(parseIncidentListPayload({ items: [], total: 0, extra: 'forbidden' })).toBeNull();
    expect(parseIncidentListPayload({ items: [] })).toBeNull();
    expect(parseIncidentListPayload(null)).toBeNull();
  });
});

describe('incident form validation', () => {
  it('accepts a valid form and prepares a trimmed payload', () => {
    expect(validateIncidentForm(VALID_FORM)).toEqual({});
    expect(toIncidentPayload(VALID_FORM)).toEqual(VALID_INPUT);
  });

  it('normalises blank raw logs to null', () => {
    expect(toIncidentPayload({ ...VALID_FORM, raw_logs: '  \n  ' })?.raw_logs).toBeNull();
  });

  it('reports all missing required fields without building a payload', () => {
    const errors = validateIncidentForm({
      title: ' ',
      description: '',
      category: '',
      severity: 'INVALID',
      service: 'x'.repeat(121),
      environment: 'y'.repeat(121),
      raw_logs: 'z'.repeat(20001),
    });

    expect(errors).toEqual({
      title: 'Enter an incident title.',
      description: 'Describe what happened and what evidence is available.',
      category: 'Enter an incident category.',
      severity: 'Choose a valid severity.',
      service: 'Keep the service name to 120 characters or fewer.',
      environment: 'Keep the environment to 120 characters or fewer.',
      raw_logs: 'Keep the raw logs to 20,000 characters or fewer.',
    });
    expect(
      toIncidentPayload({
        title: ' ',
        description: '',
        category: '',
        severity: 'HIGH',
        service: '',
        environment: '',
        raw_logs: '',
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

  it('re-runs triage for an existing incident without creating a new incident', async () => {
    const retriaged = makeIncident({
      triage: SYNTHETIC_COMPLETED_TRIAGE,
      updated_at: '2026-12-17T11:45:00Z',
    });
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValue(jsonResponse(retriaged, { requestId: 'retriage-id' }));

    const result = await retriageIncident(BASE_URL, 'incident/with space', {
      fetchImpl: fetchMock,
    });

    expect(result).toEqual({ ok: true, incident: retriaged });
    expect(fetchMock).toHaveBeenCalledWith(
      `${BASE_URL}/api/v1/incidents/incident%2Fwith%20space/triage`,
      expect.objectContaining({
        method: 'POST',
        headers: { Accept: 'application/json' },
        cache: 'no-store',
      }),
    );
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it('maps re-triage API failures and invalid responses safely', async () => {
    const unavailableFetch = vi.fn<typeof fetch>().mockResolvedValue(
      jsonResponse(
        {
          error: {
            code: 'storage_unavailable',
            message: 'Incident storage is currently unavailable.',
            request_id: 'retriage-503',
          },
        },
        { status: 503, requestId: 'retriage-503' },
      ),
    );
    await expect(
      retriageIncident(BASE_URL, 'incident-123', { fetchImpl: unavailableFetch }),
    ).resolves.toMatchObject({
      ok: false,
      kind: 'unavailable',
      message: 'The incident service is temporarily unavailable. Please try again.',
      requestId: 'retriage-503',
    });

    const missingFetch = vi.fn<typeof fetch>().mockResolvedValue(
      jsonResponse(
        {
          error: {
            code: 'not_found',
            message: 'Incident not found.',
            request_id: 'retriage-404',
          },
        },
        { status: 404, requestId: 'retriage-404' },
      ),
    );
    await expect(
      retriageIncident(BASE_URL, 'missing', { fetchImpl: missingFetch }),
    ).resolves.toMatchObject({ ok: false, kind: 'not_found', requestId: 'retriage-404' });

    const badPayloadFetch = vi
      .fn<typeof fetch>()
      .mockResolvedValue(jsonResponse({ id: 'incident-123' }, { requestId: 'retriage-bad' }));
    await expect(
      retriageIncident(BASE_URL, 'incident-123', { fetchImpl: badPayloadFetch }),
    ).resolves.toMatchObject({
      ok: false,
      kind: 'unexpected_response',
      message: 'The API returned an unexpected incident payload.',
      requestId: 'retriage-bad',
    });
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
              {
                location: ['body', 'raw_logs'],
                message: 'String should have at most 20000 characters',
                type: 'string_too_long',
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
      fieldErrors: {
        title: 'String should have at least 3 characters',
        raw_logs: 'String should have at most 20000 characters',
      },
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
