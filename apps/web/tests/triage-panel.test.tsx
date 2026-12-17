import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import { TriagePanel } from '@/components/triage-panel';

import { COMPLETED_TRIAGE, FAILED_TRIAGE, UNAVAILABLE_TRIAGE } from './incident-fixtures';

describe('TriagePanel', () => {
  it('renders the complete structured triage output with evidence and safety framing', () => {
    render(<TriagePanel triage={COMPLETED_TRIAGE} />);

    expect(screen.getByRole('heading', { level: 2, name: 'AI triage' })).toBeInTheDocument();
    expect(screen.getByText('Triage completed')).toBeInTheDocument();
    expect(screen.getByText('stub-qwen')).toBeInTheDocument();
    expect(screen.getByText('qwen-triage-test')).toBeInTheDocument();

    expect(screen.getByRole('heading', { name: 'Probable root causes' })).toBeInTheDocument();
    expect(screen.getByText('Connection pool exhaustion')).toBeInTheDocument();
    expect(screen.getByText(/Logs show pool acquisition timeouts/)).toBeInTheDocument();
    expect(screen.getByText('HIGH confidence')).toBeInTheDocument();
    expect(screen.getByText('MEDIUM confidence')).toBeInTheDocument();

    expect(screen.getByRole('heading', { name: 'Diagnostic steps' })).toBeInTheDocument();
    expect(
      screen.getByText('Inspect pool saturation metrics for the checkout service'),
    ).toBeInTheDocument();

    expect(screen.getByRole('heading', { name: 'Recommended actions' })).toBeInTheDocument();
    expect(screen.getByText('Advisory only. Review and verify before acting.')).toBeInTheDocument();
    expect(
      screen.getByText('Verify pool limits before changing configuration'),
    ).toBeInTheDocument();

    expect(screen.getByRole('heading', { name: 'Missing information' })).toBeInTheDocument();
    expect(screen.getByText('Connection pool configuration')).toBeInTheDocument();

    expect(screen.getByRole('heading', { name: 'Uncertainty notes' })).toBeInTheDocument();
    expect(screen.getByText('The exact deployment change was not supplied')).toBeInTheDocument();
  });

  it('reports when triage is unavailable without showing fabricated analysis sections', () => {
    render(<TriagePanel triage={UNAVAILABLE_TRIAGE} />);

    expect(screen.getByText('Triage unavailable')).toBeInTheDocument();
    expect(screen.getByText('unavailable')).toBeInTheDocument();
    expect(screen.getByText('Not reported')).toBeInTheDocument();
    expect(
      screen.getByText(
        'No AI analysis was generated for this incident. The incident record was stored without model output.',
      ),
    ).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Why triage is unavailable' })).toBeInTheDocument();
    expect(
      screen.getByText('No trained model or verified inference endpoint is configured.'),
    ).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Probable root causes' })).not.toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Diagnostic steps' })).not.toBeInTheDocument();
  });

  it('reports a failed triage attempt without pretending a result exists', () => {
    render(<TriagePanel triage={FAILED_TRIAGE} />);

    expect(screen.getByText('Triage failed')).toBeInTheDocument();
    expect(screen.getByText('stub-qwen')).toBeInTheDocument();
    expect(screen.getByText('qwen-triage-test')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Why triage failed' })).toBeInTheDocument();
    expect(
      screen.getByText('The model provider could not complete triage for this incident.'),
    ).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Probable root causes' })).not.toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Recommended actions' })).not.toBeInTheDocument();
  });

  it('renders explicit empty states for empty completed lists', () => {
    render(
      <TriagePanel
        triage={{
          ...COMPLETED_TRIAGE,
          result: {
            probable_root_causes: [],
            diagnostic_steps: [],
            recommended_actions: [],
            missing_information: [],
            uncertainty_notes: [],
          },
        }}
      />,
    );

    expect(screen.getByText('No probable root causes were returned.')).toBeInTheDocument();
    expect(screen.getByText('No diagnostic steps were returned.')).toBeInTheDocument();
    expect(screen.getByText('No recommended actions were returned.')).toBeInTheDocument();
    expect(screen.getByText('No missing information was reported.')).toBeInTheDocument();
    expect(screen.getByText('No uncertainty notes were reported.')).toBeInTheDocument();
  });
});
