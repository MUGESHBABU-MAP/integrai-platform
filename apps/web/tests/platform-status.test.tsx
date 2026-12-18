import { fireEvent, render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { PlatformStatus } from '@/components/platform-status';

import { jsonResponse } from './test-helpers';

const BASE_URL = 'http://localhost:8000';
const READY_BODY = { status: 'ready', checks: { mongodb: 'ok' } };
const UNAVAILABLE_MODEL = {
  available: false,
  provider: 'unavailable',
  model: null,
  synthetic: false,
  reason: 'No trained model or verified inference endpoint is configured.',
};
const MOCK_MODEL = {
  available: true,
  provider: 'mock',
  model: 'mock-incident-triage-v1',
  synthetic: true,
  reason:
    'Deterministic synthetic mock provider enabled explicitly for local development; not real AI inference.',
};

type RouteOptions = {
  readiness?: () => Promise<Response> | Response;
  model?: () => Promise<Response> | Response;
};

function mockApiFetch({ readiness, model }: RouteOptions) {
  const fetchMock = vi.fn<typeof fetch>(async (requestInput) => {
    const url =
      typeof requestInput === 'string'
        ? requestInput
        : requestInput instanceof URL
          ? requestInput.toString()
          : requestInput.url;

    if (url.endsWith('/api/v1/model/status')) {
      if (model) {
        return model();
      }
      return jsonResponse(UNAVAILABLE_MODEL, { requestId: 'model-default' });
    }
    if (url.endsWith('/health/ready')) {
      if (readiness) {
        return readiness();
      }
      return jsonResponse(READY_BODY, { requestId: 'ready-default' });
    }
    throw new Error(`Unexpected fetch URL: ${url}`);
  });
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

describe('PlatformStatus', () => {
  beforeEach(() => {
    vi.stubEnv('NEXT_PUBLIC_API_BASE_URL', BASE_URL);
  });

  it('shows loading states while readiness and model status are pending', () => {
    const pending = () => new Promise<Response>(() => undefined);
    const fetchMock = mockApiFetch({ readiness: pending, model: pending });

    render(<PlatformStatus />);

    expect(screen.getByRole('status')).toHaveTextContent('Checking platform');
    expect(screen.getByText('Checking')).toBeInTheDocument();
    expect(screen.getByText('Waiting on API')).toBeInTheDocument();
    expect(screen.getByText('Checking status')).toBeInTheDocument();
    expect(
      screen.getByText('Loading provider, model availability and synthetic status…'),
    ).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Retry connection' })).not.toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith(
      `${BASE_URL}/health/ready`,
      expect.objectContaining({ method: 'GET' }),
    );
    expect(fetchMock).toHaveBeenCalledWith(
      `${BASE_URL}/api/v1/model/status`,
      expect.objectContaining({ method: 'GET' }),
    );
  });

  it('reports the API and MongoDB as operational and shows an unavailable model provider without assuming mock', async () => {
    const fetchMock = mockApiFetch({
      readiness: () => jsonResponse(READY_BODY, { requestId: 'abcdef12-3456-7890' }),
      model: () => jsonResponse(UNAVAILABLE_MODEL, { requestId: 'modelabc-1234' }),
    });

    render(<PlatformStatus />);

    expect(await screen.findByText('Operational')).toBeInTheDocument();
    expect(screen.getByText('Connected')).toBeInTheDocument();
    expect(screen.getByText('Ready')).toBeInTheDocument();
    expect(screen.getByText('Unavailable')).toBeInTheDocument();
    expect(screen.getByText('unavailable')).toBeInTheDocument();
    expect(screen.getByText('Not reported')).toBeInTheDocument();
    expect(screen.getByText('No')).toBeInTheDocument();
    expect(screen.queryByText(/synthetic demo output/i)).not.toBeInTheDocument();
    expect(screen.queryByText('mock')).not.toBeInTheDocument();
    expect(
      screen.getByText('No trained model or verified inference endpoint is configured.'),
    ).toBeInTheDocument();
    expect(screen.getByText(/request abcdef12/)).toBeInTheDocument();
    expect(screen.getByText(/request modelabc/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Refresh status' })).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith(
      `${BASE_URL}/health/ready`,
      expect.objectContaining({ method: 'GET' }),
    );
    expect(fetchMock).toHaveBeenCalledWith(
      `${BASE_URL}/api/v1/model/status`,
      expect.objectContaining({ method: 'GET' }),
    );
  });

  it('displays synthetic mock provider metadata when that provider is active', async () => {
    mockApiFetch({
      model: () => jsonResponse(MOCK_MODEL, { requestId: 'mock-model-id' }),
    });

    render(<PlatformStatus />);

    expect(await screen.findByText('Operational')).toBeInTheDocument();
    expect(screen.getByText('Available')).toBeInTheDocument();
    expect(screen.getByText('mock')).toBeInTheDocument();
    expect(screen.getByText('mock-incident-triage-v1')).toBeInTheDocument();
    expect(screen.getByText('Yes — synthetic demo output')).toBeInTheDocument();
    expect(
      screen.getByText(
        'Deterministic synthetic mock provider enabled explicitly for local development; not real AI inference.',
      ),
    ).toBeInTheDocument();
  });

  it('reports a model status API failure while still showing infrastructure readiness', async () => {
    mockApiFetch({
      model: () =>
        jsonResponse(
          {
            error: {
              code: 'internal_error',
              message: 'Unexpected error.',
              request_id: 'model-failure-1',
            },
          },
          { status: 500, requestId: 'model-failure-1' },
        ),
    });

    render(<PlatformStatus />);

    expect(await screen.findByText('Operational')).toBeInTheDocument();
    expect(screen.getByText('Status error')).toBeInTheDocument();
    expect(screen.getByRole('alert')).toHaveTextContent('Model status could not be loaded.');
    expect(
      screen.getByText('The model status API returned an error. Please try again.'),
    ).toBeInTheDocument();
    expect(screen.getByText(/request model-fa/)).toBeInTheDocument();
  });

  it('reports a model status network failure with a safe error', async () => {
    mockApiFetch({
      model: () => Promise.reject(new TypeError('fetch failed')),
    });

    render(<PlatformStatus />);

    expect(await screen.findByText('Operational')).toBeInTheDocument();
    expect(screen.getByText('Status error')).toBeInTheDocument();
    expect(
      screen.getByText(
        'Could not reach the model status endpoint. Check that the API is running and try again.',
      ),
    ).toBeInTheDocument();
  });

  it('reports a degraded state when the API responds but MongoDB is unavailable', async () => {
    mockApiFetch({
      readiness: () =>
        jsonResponse(
          { status: 'not_ready', checks: { mongodb: 'unavailable' } },
          { status: 503, requestId: 'degraded-request' },
        ),
    });

    render(<PlatformStatus />);

    expect(await screen.findByText('Degraded')).toBeInTheDocument();
    expect(screen.getByText('Connected')).toBeInTheDocument();
    expect(screen.getAllByText('Unavailable')).toHaveLength(2);
    expect(screen.getByRole('button', { name: 'Retry connection' })).toBeInTheDocument();
  });

  it('reports an unexpected readiness response as unavailable', async () => {
    mockApiFetch({
      readiness: () =>
        new Response('<html>bad gateway</html>', {
          status: 502,
          headers: { 'content-type': 'text/html' },
        }),
    });

    render(<PlatformStatus />);

    expect(await screen.findByText('Unexpected response')).toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent('Unavailable');
    expect(screen.getByText(/Unknown/)).toBeInTheDocument();
  });

  it('reports invalid API configuration without making a request', async () => {
    vi.stubEnv('NEXT_PUBLIC_API_BASE_URL', 'not-a-url');
    const fetchMock = vi.fn<typeof fetch>();
    vi.stubGlobal('fetch', fetchMock);

    render(<PlatformStatus />);

    expect(await screen.findByText('Not configured')).toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent('Unavailable');
    expect(screen.getByText('Status error')).toBeInTheDocument();
    expect(screen.getAllByText(/The API URL is not configured correctly/)).toHaveLength(2);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('shows a failure state and recovers when the user retries', async () => {
    let attempt = 0;
    const fetchMock = vi.fn<typeof fetch>(async (requestInput) => {
      const url =
        typeof requestInput === 'string'
          ? requestInput
          : requestInput instanceof URL
            ? requestInput.toString()
            : requestInput.url;
      if (attempt === 0) {
        attempt += 1;
        throw new TypeError('fetch failed');
      }
      if (url.endsWith('/api/v1/model/status')) {
        return jsonResponse(MOCK_MODEL, { requestId: 'retry-model' });
      }
      return jsonResponse(READY_BODY, { requestId: 'retry-request' });
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<PlatformStatus />);

    expect(await screen.findByText('Unreachable')).toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent('Unavailable');

    fireEvent.click(screen.getByRole('button', { name: 'Retry connection' }));

    expect(await screen.findByText('Operational')).toBeInTheDocument();
    expect(screen.getByText('Connected')).toBeInTheDocument();
    expect(screen.getByText('mock-incident-triage-v1')).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(4);
  });
});
