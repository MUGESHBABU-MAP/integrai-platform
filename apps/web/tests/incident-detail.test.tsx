import { act, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { IncidentDetail } from '@/components/incident-detail';
import { SYNTHETIC_TRIAGE_LABEL } from '@/components/triage-panel';

import { jsonResponse } from './test-helpers';
import {
  COMPLETED_TRIAGE,
  FAILED_TRIAGE,
  makeIncident,
  SYNTHETIC_COMPLETED_TRIAGE,
  UNAVAILABLE_TRIAGE,
} from './incident-fixtures';

const BASE_URL = 'http://localhost:8000';
const INCIDENT_ID = 'incident-123';
const originalClipboard = Object.getOwnPropertyDescriptor(navigator, 'clipboard');

describe('IncidentDetail', () => {
  beforeEach(() => {
    vi.stubEnv('NEXT_PUBLIC_API_BASE_URL', BASE_URL);
  });

  afterEach(() => {
    vi.useRealTimers();
    if (originalClipboard) {
      Object.defineProperty(navigator, 'clipboard', originalClipboard);
    } else {
      Reflect.deleteProperty(navigator, 'clipboard');
    }
  });

  it('shows a loading state while the incident is being fetched', () => {
    const fetchMock = vi.fn<typeof fetch>(() => new Promise<Response>(() => undefined));
    vi.stubGlobal('fetch', fetchMock);

    render(<IncidentDetail incidentId={INCIDENT_ID} />);

    expect(screen.getByRole('status')).toHaveTextContent('Loading incident');
    expect(fetchMock).toHaveBeenCalledWith(
      `${BASE_URL}/api/v1/incidents/${INCIDENT_ID}`,
      expect.objectContaining({ method: 'GET' }),
    );
  });

  it('renders full incident detail and completed structured triage', async () => {
    const rawLogs = '2026-12-17T09:00:00Z ERROR message processing failed\nERROR retry scheduled';
    const incident = makeIncident({
      triage: COMPLETED_TRIAGE,
      raw_logs: rawLogs,
    });
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValue(jsonResponse(incident, { requestId: 'detail-request' }));
    vi.stubGlobal('fetch', fetchMock);

    render(<IncidentDetail incidentId={INCIDENT_ID} />);

    expect(
      await screen.findByRole('heading', { level: 2, name: 'Checkout API latency spike' }),
    ).toBeInTheDocument();
    expect(screen.getAllByText('HIGH')).toHaveLength(2);
    expect(screen.getByText('Open')).toBeInTheDocument();
    expect(screen.getAllByText('Performance / Latency')).toHaveLength(3);
    expect(screen.getByText('Service / source system')).toBeInTheDocument();
    expect(screen.getByText('checkout-api')).toBeInTheDocument();
    expect(screen.getByText('production')).toBeInTheDocument();
    expect(
      screen.getByText('p99 latency rose after the latest deployment and requests are timing out.'),
    ).toBeInTheDocument();
    expect(screen.getByText(INCIDENT_ID)).toHaveClass('break-all');
    expect(screen.getByRole('heading', { name: 'Raw logs' })).toBeInTheDocument();
    const rawLogsElement = screen.getByText(/ERROR message processing failed/);
    expect(rawLogsElement.tagName).toBe('PRE');
    expect(rawLogsElement.textContent).toBe(rawLogs);
    expect(rawLogsElement).toHaveClass(
      'max-h-96',
      'overflow-x-auto',
      'overflow-y-auto',
      'whitespace-pre-wrap',
      '[overflow-wrap:anywhere]',
    );
    expect(screen.getByRole('button', { name: 'Copy logs' })).toBeInTheDocument();

    expect(screen.getByText('Triage completed')).toBeInTheDocument();
    expect(screen.getByText('stub-qwen')).toBeInTheDocument();
    expect(screen.getByText('qwen-triage-test')).toBeInTheDocument();
    expect(screen.getByText('Not synthetic')).toBeInTheDocument();
    expect(screen.queryByText(SYNTHETIC_TRIAGE_LABEL)).not.toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Summary' })).toBeInTheDocument();
    expect(
      screen.getByText(
        'Checkout API latency increased after the latest deployment, consistent with connection pool saturation.',
      ),
    ).toBeInTheDocument();
    expect(screen.getByText('Incident category')).toBeInTheDocument();
    expect(screen.getByText('Escalation required')).toBeInTheDocument();
    expect(screen.getByText('No')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Probable root causes' })).toBeInTheDocument();
    expect(screen.getByText('Connection pool exhaustion')).toBeInTheDocument();
    expect(screen.getByText(/Logs show pool acquisition timeouts/)).toBeInTheDocument();
    expect(screen.getAllByText(/Supporting evidence:/)).toHaveLength(2);
    expect(
      screen.getByRole('heading', { name: 'Recommended diagnostic steps' }),
    ).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Remediation actions' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Missing information' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Uncertainty notes' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Back to incidents/ })).toHaveAttribute(
      'href',
      '/incidents',
    );
    expect(screen.getByRole('button', { name: 'Refresh incident' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Run triage again' })).toBeInTheDocument();
  });

  it('shows the synthetic output warning and explanation for synthetic completed triage', async () => {
    const incident = makeIncident({ triage: SYNTHETIC_COMPLETED_TRIAGE });
    const fetchMock = vi.fn<typeof fetch>().mockResolvedValue(jsonResponse(incident));
    vi.stubGlobal('fetch', fetchMock);

    render(<IncidentDetail incidentId={INCIDENT_ID} />);

    expect(await screen.findByText(SYNTHETIC_TRIAGE_LABEL)).toBeInTheDocument();
    expect(screen.getByRole('note', { name: 'Synthetic output notice' })).toHaveTextContent(
      /deterministic mock provider/i,
    );
    expect(screen.getByRole('note', { name: 'Synthetic output notice' })).toHaveTextContent(
      /not real model inference/i,
    );
    expect(screen.getByText('Triage completed')).toBeInTheDocument();
    expect(screen.getByText('mock')).toBeInTheDocument();
    expect(screen.getByText('mock-incident-triage-v1')).toBeInTheDocument();
    expect(screen.getByText('Synthetic demo output')).toBeInTheDocument();
    expect(screen.getByText('Yes')).toBeInTheDocument();
    expect(screen.getByText('LOW confidence')).toBeInTheDocument();
  });

  it('shows unavailable triage honestly without fabricated result sections', async () => {
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValue(jsonResponse(makeIncident({ triage: UNAVAILABLE_TRIAGE })));
    vi.stubGlobal('fetch', fetchMock);

    render(<IncidentDetail incidentId={INCIDENT_ID} />);

    expect(await screen.findByText('Triage unavailable')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Why triage is unavailable' })).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Raw logs' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Copy logs' })).not.toBeInTheDocument();
    expect(
      screen.getByText('No trained model or verified inference endpoint is configured.'),
    ).toBeInTheDocument();
    expect(screen.getByText('Not synthetic')).toBeInTheDocument();
    expect(screen.queryByText(SYNTHETIC_TRIAGE_LABEL)).not.toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Probable root causes' })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Run triage again' })).toBeInTheDocument();
  });

  it('copies the exact raw logs and shows a temporary Copied confirmation', async () => {
    const rawLogs = '  first line  \n\tsecond line\nthird line  ';
    const incident = makeIncident({ raw_logs: rawLogs });
    const fetchMock = vi.fn<typeof fetch>().mockResolvedValue(jsonResponse(incident));
    vi.stubGlobal('fetch', fetchMock);
    const writeText = vi.fn<(text: string) => Promise<void>>().mockResolvedValue(undefined);
    Object.defineProperty(navigator, 'clipboard', {
      configurable: true,
      value: { writeText },
    });

    render(<IncidentDetail incidentId={INCIDENT_ID} />);

    await screen.findByRole('heading', { level: 2, name: 'Checkout API latency spike' });
    vi.useFakeTimers();
    try {
      await act(async () => {
        fireEvent.click(screen.getByRole('button', { name: 'Copy logs' }));
      });

      expect(writeText).toHaveBeenCalledTimes(1);
      expect(writeText).toHaveBeenCalledWith(rawLogs);
      expect(screen.getByText('Copied')).toBeInTheDocument();

      act(() => {
        vi.advanceTimersByTime(2000);
      });
      expect(screen.queryByText('Copied')).not.toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  });

  it('handles clipboard write failures gracefully', async () => {
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValue(jsonResponse(makeIncident({ raw_logs: 'ERROR retry scheduled' })));
    vi.stubGlobal('fetch', fetchMock);
    const writeText = vi
      .fn<(text: string) => Promise<void>>()
      .mockRejectedValue(new Error('clipboard denied'));
    Object.defineProperty(navigator, 'clipboard', {
      configurable: true,
      value: { writeText },
    });

    render(<IncidentDetail incidentId={INCIDENT_ID} />);

    await screen.findByRole('heading', { level: 2, name: 'Checkout API latency spike' });
    fireEvent.click(screen.getByRole('button', { name: 'Copy logs' }));

    expect(
      await screen.findByText('Could not copy logs. Select the text and copy it manually.'),
    ).toBeInTheDocument();
    expect(screen.queryByText('Copied')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Copy logs' })).toBeEnabled();
  });

  it('handles an unavailable clipboard API gracefully', async () => {
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValue(jsonResponse(makeIncident({ raw_logs: 'ERROR retry scheduled' })));
    vi.stubGlobal('fetch', fetchMock);
    Reflect.deleteProperty(navigator, 'clipboard');

    render(<IncidentDetail incidentId={INCIDENT_ID} />);

    await screen.findByRole('heading', { level: 2, name: 'Checkout API latency spike' });
    fireEvent.click(screen.getByRole('button', { name: 'Copy logs' }));

    expect(
      await screen.findByText('Could not copy logs. Select the text and copy it manually.'),
    ).toBeInTheDocument();
    expect(screen.queryByText('Copied')).not.toBeInTheDocument();
  });

  it('shows a failed triage state with its reason', async () => {
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValue(jsonResponse(makeIncident({ triage: FAILED_TRIAGE })));
    vi.stubGlobal('fetch', fetchMock);

    render(<IncidentDetail incidentId={INCIDENT_ID} />);

    expect(await screen.findByText('Triage failed')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Why triage failed' })).toBeInTheDocument();
    expect(
      screen.getByText('The model provider could not complete triage for this incident.'),
    ).toBeInTheDocument();
    expect(screen.getByText('Not synthetic')).toBeInTheDocument();
    expect(screen.queryByText(SYNTHETIC_TRIAGE_LABEL)).not.toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Remediation actions' })).not.toBeInTheDocument();
  });

  it('shows a clear not-found state without a retry button', async () => {
    const fetchMock = vi.fn<typeof fetch>().mockResolvedValue(
      jsonResponse(
        {
          error: {
            code: 'not_found',
            message: 'Incident not found.',
            request_id: 'missing-request',
          },
        },
        { status: 404, requestId: 'missing-request' },
      ),
    );
    vi.stubGlobal('fetch', fetchMock);

    render(<IncidentDetail incidentId={INCIDENT_ID} />);

    expect(await screen.findByRole('heading', { name: 'Incident not found' })).toBeInTheDocument();
    expect(screen.getByText(/does not exist in the current workspace tenant/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Return to incidents' })).toHaveAttribute(
      'href',
      '/incidents',
    );
    expect(
      screen.queryByRole('button', { name: 'Retry loading incident' }),
    ).not.toBeInTheDocument();
  });

  it('shows a load failure with request trace and recovers on retry', async () => {
    const incident = makeIncident();
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockRejectedValueOnce(new TypeError('fetch failed'))
      .mockResolvedValueOnce(jsonResponse(incident));
    vi.stubGlobal('fetch', fetchMock);

    render(<IncidentDetail incidentId={INCIDENT_ID} />);

    expect(
      await screen.findByRole('heading', { name: 'Incident could not be loaded' }),
    ).toBeInTheDocument();
    expect(screen.getByText(/Could not reach the IntegrAI API/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Retry loading incident' }));

    expect(
      await screen.findByRole('heading', { level: 2, name: 'Checkout API latency spike' }),
    ).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it('shows an unexpected payload failure with request trace', async () => {
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValue(
        jsonResponse({ id: 'incident-123' }, { requestId: 'bad-payload-request' }),
      );
    vi.stubGlobal('fetch', fetchMock);

    render(<IncidentDetail incidentId={INCIDENT_ID} />);

    expect(
      await screen.findByRole('heading', { name: 'Incident could not be loaded' }),
    ).toBeInTheDocument();
    expect(
      screen.getByText('The API returned an unexpected incident payload.'),
    ).toBeInTheDocument();
    expect(screen.getByText('Request bad-payl')).toBeInTheDocument();
  });

  it('reports invalid API configuration without making a request', async () => {
    vi.stubEnv('NEXT_PUBLIC_API_BASE_URL', 'not-a-url');
    const fetchMock = vi.fn<typeof fetch>();
    vi.stubGlobal('fetch', fetchMock);

    render(<IncidentDetail incidentId={INCIDENT_ID} />);

    expect(
      await screen.findByRole('heading', { name: 'Incident could not be loaded' }),
    ).toBeInTheDocument();
    expect(screen.getByText(/The API URL is not configured correctly/)).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('re-runs triage, shows loading, and updates the incident detail from the returned response', async () => {
    const original = makeIncident({
      triage: UNAVAILABLE_TRIAGE,
      updated_at: '2026-12-17T10:15:00Z',
    });
    const retriaged = makeIncident({
      triage: SYNTHETIC_COMPLETED_TRIAGE,
      updated_at: '2026-12-17T11:45:00Z',
    });
    let resolveRetriage: ((response: Response) => void) | undefined;
    const retriagePromise = new Promise<Response>((resolve) => {
      resolveRetriage = resolve;
    });
    const fetchMock = vi.fn<typeof fetch>(async (requestInput, init) => {
      const url =
        typeof requestInput === 'string'
          ? requestInput
          : requestInput instanceof URL
            ? requestInput.toString()
            : requestInput.url;
      if (url.endsWith(`/api/v1/incidents/${INCIDENT_ID}/triage`)) {
        expect(init?.method).toBe('POST');
        return retriagePromise;
      }
      return jsonResponse(original);
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<IncidentDetail incidentId={INCIDENT_ID} />);
    expect(await screen.findByText('Triage unavailable')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Run triage again' }));

    const runningButton = screen.getByRole('button', { name: 'Running triage…' });
    expect(runningButton).toBeDisabled();
    expect(screen.getByRole('status')).toHaveTextContent('Running triage for this incident…');

    await act(async () => {
      resolveRetriage?.(jsonResponse(retriaged, { requestId: 'retriage-success' }));
    });

    expect(await screen.findByText(SYNTHETIC_TRIAGE_LABEL)).toBeInTheDocument();
    expect(screen.getByText('Triage updated from the configured provider.')).toBeInTheDocument();
    expect(screen.getByText('mock-incident-triage-v1')).toBeInTheDocument();
    expect(
      screen.getByText('Illustrative synthetic output from MockModelProvider for this incident.'),
    ).toBeInTheDocument();
    expect(screen.getAllByText('HIGH')).toHaveLength(2);
    expect(screen.getByText('Yes')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Run triage again' })).toBeEnabled();
    expect(
      screen.getByRole('heading', { level: 2, name: 'Checkout API latency spike' }),
    ).toBeInTheDocument();

    const triageCalls = fetchMock.mock.calls.filter(([requestInput]) => {
      const url =
        typeof requestInput === 'string'
          ? requestInput
          : requestInput instanceof URL
            ? requestInput.toString()
            : requestInput.url;
      return url.endsWith(`/api/v1/incidents/${INCIDENT_ID}/triage`);
    });
    expect(triageCalls).toHaveLength(1);
    expect(triageCalls[0]?.[1]).toMatchObject({ method: 'POST' });
  });

  it('prevents duplicate re-triage submissions while a request is running', async () => {
    const original = makeIncident({ triage: UNAVAILABLE_TRIAGE });
    const retriaged = makeIncident({ triage: SYNTHETIC_COMPLETED_TRIAGE });
    let resolveRetriage: ((response: Response) => void) | undefined;
    const retriagePromise = new Promise<Response>((resolve) => {
      resolveRetriage = resolve;
    });
    const fetchMock = vi.fn<typeof fetch>(async (requestInput) => {
      const url =
        typeof requestInput === 'string'
          ? requestInput
          : requestInput instanceof URL
            ? requestInput.toString()
            : requestInput.url;
      if (url.endsWith(`/api/v1/incidents/${INCIDENT_ID}/triage`)) {
        return retriagePromise;
      }
      return jsonResponse(original);
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<IncidentDetail incidentId={INCIDENT_ID} />);
    await screen.findByText('Triage unavailable');

    const button = screen.getByRole('button', { name: 'Run triage again' });
    fireEvent.click(button);
    fireEvent.click(button);
    fireEvent.click(screen.getByRole('button', { name: 'Running triage…' }));

    const triageCallsWhileRunning = fetchMock.mock.calls.filter(([requestInput]) => {
      const url =
        typeof requestInput === 'string'
          ? requestInput
          : requestInput instanceof URL
            ? requestInput.toString()
            : requestInput.url;
      return url.endsWith(`/api/v1/incidents/${INCIDENT_ID}/triage`);
    });
    expect(triageCallsWhileRunning).toHaveLength(1);
    expect(screen.getByRole('button', { name: 'Running triage…' })).toBeDisabled();

    await act(async () => {
      resolveRetriage?.(jsonResponse(retriaged));
    });
    expect(await screen.findByText(SYNTHETIC_TRIAGE_LABEL)).toBeInTheDocument();
    expect(
      fetchMock.mock.calls.filter(([requestInput]) => {
        const url =
          typeof requestInput === 'string'
            ? requestInput
            : requestInput instanceof URL
              ? requestInput.toString()
              : requestInput.url;
        return url.endsWith(`/api/v1/incidents/${INCIDENT_ID}/triage`);
      }),
    ).toHaveLength(1);
  });

  it('shows a re-triage API failure and keeps the existing incident detail', async () => {
    const original = makeIncident({ triage: UNAVAILABLE_TRIAGE });
    const fetchMock = vi.fn<typeof fetch>(async (requestInput) => {
      const url =
        typeof requestInput === 'string'
          ? requestInput
          : requestInput instanceof URL
            ? requestInput.toString()
            : requestInput.url;
      if (url.endsWith(`/api/v1/incidents/${INCIDENT_ID}/triage`)) {
        return jsonResponse(
          {
            error: {
              code: 'storage_unavailable',
              message: 'Incident storage is currently unavailable.',
              request_id: 'retriage-fail-1234',
            },
          },
          { status: 503, requestId: 'retriage-fail-1234' },
        );
      }
      return jsonResponse(original);
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<IncidentDetail incidentId={INCIDENT_ID} />);
    await screen.findByText('Triage unavailable');

    fireEvent.click(screen.getByRole('button', { name: 'Run triage again' }));

    expect(await screen.findByText('Triage could not be refreshed.')).toBeInTheDocument();
    expect(
      screen.getByText('The incident service is temporarily unavailable. Please try again.'),
    ).toBeInTheDocument();
    expect(screen.getByText('Request retriage')).toBeInTheDocument();
    expect(screen.getByText('Triage unavailable')).toBeInTheDocument();
    expect(
      screen.getByText('No trained model or verified inference endpoint is configured.'),
    ).toBeInTheDocument();
    expect(screen.queryByText(SYNTHETIC_TRIAGE_LABEL)).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Run triage again' })).toBeEnabled();
    expect(
      screen.getByRole('heading', { level: 2, name: 'Checkout API latency spike' }),
    ).toBeInTheDocument();
  });
});
