import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import HomePage from '@/app/page';

import { jsonResponse } from './test-helpers';

describe('HomePage', () => {
  it('introduces IntegrAI while clearly separating planned capabilities from available ones', async () => {
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValue(jsonResponse({ status: 'ready', checks: { mongodb: 'ok' } }));
    vi.stubGlobal('fetch', fetchMock);

    render(<HomePage />);

    const heading = screen.getByRole('heading', { level: 1 });
    expect(heading).toHaveTextContent('When systems fail, make the next move clear.');
    expect(screen.getByText('AI integration is pending.')).toBeInTheDocument();
    expect(screen.getByText('Model integration pending')).toBeInTheDocument();
    expect(screen.getAllByText('Planned').length).toBeGreaterThanOrEqual(4);
    expect(screen.getByRole('heading', { name: 'Built in Phase 1' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Not enabled in this build' })).toBeInTheDocument();
    expect(screen.getByText(/No AI inference enabled/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Skip to content' })).toHaveAttribute(
      'href',
      '#main-content',
    );

    expect(await screen.findByText('Operational')).toBeInTheDocument();
  });
});
