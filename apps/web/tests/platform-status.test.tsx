import { fireEvent, render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { PlatformStatus } from '@/components/platform-status';

import { jsonResponse } from './test-helpers';

const READY_BODY = { status: 'ready', checks: { mongodb: 'ok' } };

describe('PlatformStatus', () => {
  beforeEach(() => {
    vi.stubEnv('NEXT_PUBLIC_API_BASE_URL', 'http://localhost:8000');
  });

  it('shows a loading state while the readiness request is pending', () => {
    const fetchMock = vi.fn<typeof fetch>(() => new Promise<Response>(() => undefined));
    vi.stubGlobal('fetch', fetchMock);

    render(<PlatformStatus />);

    expect(screen.getByRole('status')).toHaveTextContent('Checking platform');
    expect(screen.getByText('Checking')).toBeInTheDocument();
    expect(screen.getByText('Waiting on API')).toBeInTheDocument();
    expect(screen.getByText('Pending')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Retry connection' })).not.toBeInTheDocument();
  });

  it('reports the API and MongoDB as operational without claiming AI is available', async () => {
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValue(jsonResponse(READY_BODY, { requestId: 'abcdef12-3456-7890' }));
    vi.stubGlobal('fetch', fetchMock);

    render(<PlatformStatus />);

    expect(await screen.findByText('Operational')).toBeInTheDocument();
    expect(screen.getByText('Connected')).toBeInTheDocument();
    expect(screen.getByText('Ready')).toBeInTheDocument();
    expect(screen.getByText('Pending')).toBeInTheDocument();
    expect(screen.getByText('No trained model or verified endpoint yet')).toBeInTheDocument();
    expect(screen.getByText(/request abcdef12/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Refresh status' })).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith(
      'http://localhost:8000/health/ready',
      expect.objectContaining({ method: 'GET' }),
    );
  });

  it('reports a degraded state when the API responds but MongoDB is unavailable', async () => {
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValue(
        jsonResponse(
          { status: 'not_ready', checks: { mongodb: 'unavailable' } },
          { status: 503, requestId: 'degraded-request' },
        ),
      );
    vi.stubGlobal('fetch', fetchMock);

    render(<PlatformStatus />);

    expect(await screen.findByText('Degraded')).toBeInTheDocument();
    expect(screen.getByText('Connected')).toBeInTheDocument();
    expect(screen.getByText('Unavailable')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Retry connection' })).toBeInTheDocument();
  });

  it('reports an unexpected response as unavailable', async () => {
    const fetchMock = vi.fn<typeof fetch>().mockResolvedValue(
      new Response('<html>bad gateway</html>', {
        status: 502,
        headers: { 'content-type': 'text/html' },
      }),
    );
    vi.stubGlobal('fetch', fetchMock);

    render(<PlatformStatus />);

    expect(await screen.findByText('Unexpected response')).toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent('Unavailable');
    expect(screen.getByText('Unknown')).toBeInTheDocument();
  });

  it('reports invalid API configuration without making a request', async () => {
    vi.stubEnv('NEXT_PUBLIC_API_BASE_URL', 'not-a-url');
    const fetchMock = vi.fn<typeof fetch>();
    vi.stubGlobal('fetch', fetchMock);

    render(<PlatformStatus />);

    expect(await screen.findByText('Not configured')).toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent('Unavailable');
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('shows a failure state and recovers when the user retries', async () => {
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockRejectedValueOnce(new TypeError('fetch failed'))
      .mockResolvedValueOnce(jsonResponse(READY_BODY, { requestId: 'retry-request' }));
    vi.stubGlobal('fetch', fetchMock);

    render(<PlatformStatus />);

    expect(await screen.findByText('Unreachable')).toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent('Unavailable');
    expect(screen.getByText('Unknown')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Retry connection' }));

    expect(await screen.findByText('Operational')).toBeInTheDocument();
    expect(screen.getByText('Connected')).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });
});
