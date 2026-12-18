import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import HomePage from '@/app/page';

import { jsonResponse } from './test-helpers';

describe('HomePage', () => {
  it('introduces IntegrAI with live model status instead of hardcoded pending AI messaging', async () => {
    const fetchMock = vi.fn<typeof fetch>(async (requestInput) => {
      const url =
        typeof requestInput === 'string'
          ? requestInput
          : requestInput instanceof URL
            ? requestInput.toString()
            : requestInput.url;
      if (url.endsWith('/api/v1/model/status')) {
        return jsonResponse({
          available: true,
          provider: 'mock',
          model: 'mock-incident-triage-v1',
          synthetic: true,
          reason:
            'Deterministic synthetic mock provider enabled explicitly for local development; not real AI inference.',
        });
      }
      return jsonResponse({ status: 'ready', checks: { mongodb: 'ok' } });
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<HomePage />);

    const heading = screen.getByRole('heading', { level: 1 });
    expect(heading).toHaveTextContent('When systems fail, make the next move clear.');
    expect(screen.getByText('Triage follows the configured provider.')).toBeInTheDocument();
    expect(screen.queryByText('AI integration is pending.')).not.toBeInTheDocument();
    expect(screen.queryByText('Model integration pending')).not.toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Model status/ })).toHaveAttribute(
      'href',
      '/#platform-status',
    );
    expect(screen.getAllByText('Planned').length).toBeGreaterThanOrEqual(4);
    expect(screen.getByRole('heading', { name: 'Built and available' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Not enabled by default' })).toBeInTheDocument();
    expect(
      screen.getByText(
        'Incident submission, MongoDB storage, listing, detail and re-triage actions',
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        'Nine-field triage display with explicit completed, unavailable and failed states',
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByText('Production-grade AI inference and model evaluation'),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/No real AI inference without a verified provider/),
    ).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Open incident workspace' })).toHaveAttribute(
      'href',
      '/incidents',
    );
    expect(screen.getByRole('link', { name: 'Skip to content' })).toHaveAttribute(
      'href',
      '#main-content',
    );

    expect(await screen.findByText('Operational')).toBeInTheDocument();
    expect(await screen.findByText('mock-incident-triage-v1')).toBeInTheDocument();
    expect(screen.getByText('Yes — synthetic demo output')).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith(
      'http://localhost:8000/api/v1/model/status',
      expect.objectContaining({ method: 'GET' }),
    );
  });
});
