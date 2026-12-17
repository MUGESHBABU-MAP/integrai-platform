import type { CompletedTriageState, Incident, IncompleteTriageState } from '@/lib/incidents';

export const COMPLETED_TRIAGE: CompletedTriageState = {
  status: 'completed',
  provider: 'stub-qwen',
  model: 'qwen-triage-test',
  reason: null,
  result: {
    probable_root_causes: [
      {
        cause: 'Connection pool exhaustion',
        evidence: 'Logs show pool acquisition timeouts before the latency spike.',
        confidence: 'HIGH',
      },
      {
        cause: 'Deployment increased query volume',
        evidence: 'The latest release added a retry loop on the checkout path.',
        confidence: 'MEDIUM',
      },
    ],
    diagnostic_steps: [
      'Inspect pool saturation metrics for the checkout service',
      'Compare query volume before and after the latest deployment',
    ],
    recommended_actions: ['Verify pool limits before changing configuration'],
    missing_information: ['Connection pool configuration', 'Deployment diff'],
    uncertainty_notes: ['The exact deployment change was not supplied'],
  },
};

export const UNAVAILABLE_TRIAGE: IncompleteTriageState = {
  status: 'unavailable',
  provider: 'unavailable',
  model: null,
  reason: 'No trained model or verified inference endpoint is configured.',
  result: null,
};

export const FAILED_TRIAGE: IncompleteTriageState = {
  status: 'failed',
  provider: 'stub-qwen',
  model: 'qwen-triage-test',
  reason: 'The model provider could not complete triage for this incident.',
  result: null,
};

export const BASE_INCIDENT: Incident = {
  id: 'incident-123',
  title: 'Checkout API latency spike',
  description: 'p99 latency rose after the latest deployment and requests are timing out.',
  category: 'Performance / Latency',
  severity: 'HIGH',
  service: 'checkout-api',
  environment: 'production',
  status: 'open',
  created_at: '2026-12-17T10:15:00Z',
  updated_at: '2026-12-17T10:15:00Z',
  triage: UNAVAILABLE_TRIAGE,
};

export function makeIncident(overrides: Partial<Incident> = {}): Incident {
  return { ...BASE_INCIDENT, ...overrides };
}
