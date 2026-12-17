import { fireEvent, render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { IncidentDetail } from '@/components/incident-detail';

import { jsonResponse } from './test-helpers';
import {
  COMPLETED_TRIAGE,
  FAILED_TRIAGE,
  makeIncident,
  UNAVAILABLE_TRIAGE,
} from './incident-fixtures';

const BASE_URL = 'http://localhost:8000';
const INCIDENT_ID = 'incident-123';

describe('IncidentDetail', () => {
  beforeEach(() => {
    vi.stubEnv('NEXT_PUBLIC_API_BASE_URL', BASE_URL);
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
    const incident = makeIncident({ triage: COMPLETED_TRIAGE });
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValue(jsonResponse(incident, { requestId: 'detail-request' }));
    vi.stubGlobal('fetch', fetchMock);

    render(<IncidentDetail incidentId={INCIDENT_ID} />);

    expect(
      await screen.findByRole('heading', { level: 2, name: 'Checkout API latency spike' }),
    ).toBeInTheDocument();
    expect(screen.getByText('HIGH')).toBeInTheDocument();
    expect(screen.getByText('Open')).toBeInTheDocument();
    expect(screen.getAllByText('Performance / Latency')).toHaveLength(2);
    expect(screen.getByText('checkout-api')).toBeInTheDocument();
    expect(screen.getByText('production')).toBeInTheDocument();
    expect(
      screen.getByText('p99 latency rose after the latest deployment and requests are timing out.'),
    ).toBeInTheDocument();
    expect(screen.getByText(INCIDENT_ID)).toBeInTheDocument();

    expect(screen.getByText('Triage completed')).toBeInTheDocument();
    expect(screen.getByText('stub-qwen')).toBeInTheDocument();
    expect(screen.getByText('qwen-triage-test')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Probable root causes' })).toBeInTheDocument();
    expect(screen.getByText('Connection pool exhaustion')).toBeInTheDocument();
    expect(screen.getByText(/Logs show pool acquisition timeouts/)).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Diagnostic steps' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Missing information' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Back to incidents/ })).toHaveAttribute(
      'href',
      '/incidents',
    );
    expect(screen.getByRole('button', { name: 'Refresh incident' })).toBeInTheDocument();
  });

  it('shows unavailable triage honestly without fabricated result sections', async () => {
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValue(jsonResponse(makeIncident({ triage: UNAVAILABLE_TRIAGE })));
    vi.stubGlobal('fetch', fetchMock);

    render(<IncidentDetail incidentId={INCIDENT_ID} />);

    expect(await screen.findByText('Triage unavailable')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Why triage is unavailable' })).toBeInTheDocument();
    expect(
      screen.getByText('No trained model or verified inference endpoint is configured.'),
    ).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Probable root causes' })).not.toBeInTheDocument();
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
    expect(screen.queryByRole('heading', { name: 'Recommended actions' })).not.toBeInTheDocument();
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
});
