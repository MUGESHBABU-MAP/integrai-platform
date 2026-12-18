import { fireEvent, render, screen, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { IncidentWorkspace } from '@/components/incident-workspace';

import { jsonResponse } from './test-helpers';
import { makeIncident } from './incident-fixtures';

const BASE_URL = 'http://localhost:8000';

async function fillValidForm() {
  fireEvent.change(screen.getByLabelText('Title'), {
    target: { value: '  Checkout API latency spike  ' },
  });
  fireEvent.change(screen.getByLabelText('Description'), {
    target: {
      value: '  p99 latency rose after the latest deployment and requests are timing out.  ',
    },
  });
  fireEvent.change(screen.getByLabelText('Category'), {
    target: { value: '  Performance / Latency  ' },
  });
  fireEvent.change(screen.getByLabelText('Severity'), { target: { value: 'CRITICAL' } });
  fireEvent.change(screen.getByLabelText(/^Service/), {
    target: { value: '  checkout-api  ' },
  });
  fireEvent.change(screen.getByLabelText(/^Environment/), { target: { value: '   ' } });
  fireEvent.change(screen.getByLabelText(/^Raw logs/), {
    target: {
      value: '  2026-12-17T09:00:00Z ERROR message processing failed\nERROR retry scheduled  ',
    },
  });
}

describe('IncidentWorkspace', () => {
  beforeEach(() => {
    vi.stubEnv('NEXT_PUBLIC_API_BASE_URL', BASE_URL);
  });

  it('shows a loading state while incidents are being fetched', () => {
    const fetchMock = vi.fn<typeof fetch>(() => new Promise<Response>(() => undefined));
    vi.stubGlobal('fetch', fetchMock);

    render(<IncidentWorkspace />);

    expect(screen.getByRole('status')).toHaveTextContent('Loading incidents');
    expect(fetchMock).toHaveBeenCalledWith(
      `${BASE_URL}/api/v1/incidents`,
      expect.objectContaining({ method: 'GET' }),
    );
  });

  it('shows a clear empty state when no incidents exist', async () => {
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValue(jsonResponse({ items: [], total: 0 }));
    vi.stubGlobal('fetch', fetchMock);

    render(<IncidentWorkspace />);

    expect(await screen.findByText('No incidents recorded yet')).toBeInTheDocument();
    expect(screen.getByText(/Submit the first incident using the form/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Refresh' })).toBeEnabled();
  });

  it('renders recorded incidents with status, severity, category and detail links', async () => {
    const newest = makeIncident({
      id: 'incident-new',
      title: 'Database failover completed',
      category: 'Availability / Failover',
      severity: 'CRITICAL',
      service: 'orders-db',
      environment: 'production',
    });
    const older = makeIncident({
      id: 'incident-old',
      title: 'Checkout API latency spike',
      category: 'Performance / Latency',
      severity: 'HIGH',
      service: null,
      environment: null,
    });
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValue(jsonResponse({ items: [newest, older], total: 2 }));
    vi.stubGlobal('fetch', fetchMock);

    render(<IncidentWorkspace />);

    expect(await screen.findByText('Database failover completed')).toBeInTheDocument();
    const listRegion = screen.getByRole('region', { name: 'Recorded incidents' });
    expect(within(listRegion).getByText('Checkout API latency spike')).toBeInTheDocument();
    expect(within(listRegion).getByText('2 incidents')).toBeInTheDocument();
    expect(within(listRegion).getByText('CRITICAL')).toBeInTheDocument();
    expect(within(listRegion).getByText('HIGH')).toBeInTheDocument();
    expect(within(listRegion).getAllByText('Open')).toHaveLength(2);
    expect(within(listRegion).getByText('Availability / Failover')).toBeInTheDocument();
    expect(within(listRegion).getByText(/orders-db/)).toBeInTheDocument();

    const detailLinks = screen.getAllByRole('link', {
      name: 'View details for Database failover completed',
    });
    expect(detailLinks).toHaveLength(1);
    expect(detailLinks[0]).toHaveAttribute('href', '/incidents/incident-new');
    expect(screen.getByRole('link', { name: 'Database failover completed' })).toHaveAttribute(
      'href',
      '/incidents/incident-new',
    );
  });

  it('shows a load failure with request trace and recovers on retry', async () => {
    const incident = makeIncident();
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockRejectedValueOnce(new TypeError('fetch failed'))
      .mockResolvedValueOnce(jsonResponse({ items: [incident], total: 1 }));
    vi.stubGlobal('fetch', fetchMock);

    render(<IncidentWorkspace />);

    expect(await screen.findByText('Incidents could not be loaded')).toBeInTheDocument();
    expect(screen.getByText(/Could not reach the IntegrAI API/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Retry loading incidents' }));

    expect(
      await screen.findByRole('link', { name: 'Checkout API latency spike' }),
    ).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it('reports invalid API configuration without making a request', async () => {
    vi.stubEnv('NEXT_PUBLIC_API_BASE_URL', 'not-a-url');
    const fetchMock = vi.fn<typeof fetch>();
    vi.stubGlobal('fetch', fetchMock);

    render(<IncidentWorkspace />);

    expect(await screen.findByText('Incidents could not be loaded')).toBeInTheDocument();
    expect(screen.getByText(/The API URL is not configured correctly/)).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('validates required fields in the browser before submitting', async () => {
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValue(jsonResponse({ items: [], total: 0 }));
    vi.stubGlobal('fetch', fetchMock);

    render(<IncidentWorkspace />);
    await screen.findByText('No incidents recorded yet');

    fireEvent.click(screen.getByRole('button', { name: 'Submit incident' }));

    expect(screen.getByText('Enter an incident title.')).toBeInTheDocument();
    expect(
      screen.getByText('Describe what happened and what evidence is available.'),
    ).toBeInTheDocument();
    expect(screen.getByText('Enter an incident category.')).toBeInTheDocument();
    expect(screen.getByLabelText('Title')).toHaveAttribute('aria-invalid', 'true');
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it('submits a trimmed incident, updates the list and resets the form', async () => {
    const created = makeIncident({
      id: 'incident-created',
      severity: 'CRITICAL',
      environment: null,
    });
    const fetchMock = vi.fn<typeof fetch>(async (requestInput, init) => {
      const url =
        typeof requestInput === 'string'
          ? requestInput
          : requestInput instanceof URL
            ? requestInput.toString()
            : requestInput.url;
      expect(url).toBe(`${BASE_URL}/api/v1/incidents`);
      if (init?.method === 'POST') {
        return jsonResponse(created, { status: 201, requestId: 'created-request' });
      }
      return jsonResponse({ items: [], total: 0 });
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<IncidentWorkspace />);
    await screen.findByText('No incidents recorded yet');
    await fillValidForm();
    fireEvent.click(screen.getByRole('button', { name: 'Submit incident' }));

    expect(await screen.findByText('Incident submitted.')).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(2);

    const postCall = fetchMock.mock.calls.find(([, init]) => init?.method === 'POST');
    expect(postCall).toBeDefined();
    expect(JSON.parse(String(postCall?.[1]?.body))).toEqual({
      title: 'Checkout API latency spike',
      description: 'p99 latency rose after the latest deployment and requests are timing out.',
      category: 'Performance / Latency',
      severity: 'CRITICAL',
      service: 'checkout-api',
      environment: null,
      raw_logs: '2026-12-17T09:00:00Z ERROR message processing failed\nERROR retry scheduled',
    });

    const detailLinks = screen.getAllByRole('link', { name: 'Checkout API latency spike' });
    expect(detailLinks.length).toBeGreaterThanOrEqual(1);
    detailLinks.forEach((link) => {
      expect(link).toHaveAttribute('href', '/incidents/incident-created');
    });
    expect(
      screen.getByRole('link', { name: 'View details for Checkout API latency spike' }),
    ).toHaveAttribute('href', '/incidents/incident-created');
    expect(screen.getByLabelText('Title')).toHaveValue('');
    expect(screen.getByLabelText('Description')).toHaveValue('');
    expect(screen.getByLabelText('Category')).toHaveValue('');
    expect(screen.getByLabelText('Severity')).toHaveValue('HIGH');
    expect(screen.getByLabelText(/^Raw logs/)).toHaveValue('');
    expect(screen.getByText('1 incident')).toBeInTheDocument();
  });

  it('shows backend validation field errors and keeps the entered values', async () => {
    const fetchMock = vi.fn<typeof fetch>(async (_requestInput, init) => {
      if (init?.method === 'POST') {
        return jsonResponse(
          {
            error: {
              code: 'validation_error',
              message: 'Request validation failed.',
              request_id: 'server-req-1234',
              details: [
                {
                  location: ['body', 'title'],
                  message: 'String should have at least 3 characters',
                  type: 'string_too_short',
                },
              ],
            },
          },
          { status: 422, requestId: 'server-req-1234' },
        );
      }
      return jsonResponse({ items: [], total: 0 });
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<IncidentWorkspace />);
    await screen.findByText('No incidents recorded yet');
    await fillValidForm();
    fireEvent.click(screen.getByRole('button', { name: 'Submit incident' }));

    expect(await screen.findByText('Incident was not submitted.')).toBeInTheDocument();
    expect(screen.getByText('Check the highlighted fields and try again.')).toBeInTheDocument();
    expect(screen.getByText('String should have at least 3 characters')).toBeInTheDocument();
    expect(screen.getByText('Request server-r')).toBeInTheDocument();
    expect(screen.getByLabelText('Title')).toHaveAttribute('aria-invalid', 'true');
    expect(screen.getByLabelText('Title')).toHaveValue('  Checkout API latency spike  ');
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it('shows a temporary service error when submission storage is unavailable', async () => {
    const fetchMock = vi.fn<typeof fetch>(async (_requestInput, init) => {
      if (init?.method === 'POST') {
        return jsonResponse(
          {
            error: {
              code: 'storage_unavailable',
              message: 'Incident storage is currently unavailable.',
              request_id: 'storage-req-99',
            },
          },
          { status: 503, requestId: 'storage-req-99' },
        );
      }
      return jsonResponse({ items: [], total: 0 });
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<IncidentWorkspace />);
    await screen.findByText('No incidents recorded yet');
    await fillValidForm();
    fireEvent.click(screen.getByRole('button', { name: 'Submit incident' }));

    expect(await screen.findByText('Incident was not submitted.')).toBeInTheDocument();
    expect(
      screen.getByText('The incident service is temporarily unavailable. Please try again.'),
    ).toBeInTheDocument();
    expect(screen.getByText('Request storage-')).toBeInTheDocument();
    expect(screen.getByLabelText('Title')).toHaveValue('  Checkout API latency spike  ');
  });

  it('shows a configuration error on submit if the API URL becomes invalid', async () => {
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValue(jsonResponse({ items: [], total: 0 }));
    vi.stubGlobal('fetch', fetchMock);

    render(<IncidentWorkspace />);
    await screen.findByText('No incidents recorded yet');
    vi.stubEnv('NEXT_PUBLIC_API_BASE_URL', 'not-a-url');
    await fillValidForm();
    fireEvent.click(screen.getByRole('button', { name: 'Submit incident' }));

    expect(await screen.findByText('Incident was not submitted.')).toBeInTheDocument();
    expect(screen.getByText(/The API URL is not configured correctly/)).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
});
