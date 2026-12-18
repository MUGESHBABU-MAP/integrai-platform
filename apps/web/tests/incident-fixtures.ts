import type { CompletedTriageState, Incident, IncompleteTriageState } from '@/lib/incidents';

export const COMPLETED_TRIAGE: CompletedTriageState = {
  status: 'completed',
  provider: 'stub-qwen',
  model: 'qwen-triage-test',
  synthetic: false,
  reason: null,
  result: {
    incident_category: 'Performance / Latency',
    severity: 'HIGH',
    summary:
      'Checkout API latency increased after the latest deployment, consistent with connection pool saturation.',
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
    escalation_required: false,
    uncertainty_notes: ['The exact deployment change was not supplied'],
  },
};

export const SYNTHETIC_COMPLETED_TRIAGE: CompletedTriageState = {
  status: 'completed',
  provider: 'mock',
  model: 'mock-incident-triage-v1',
  synthetic: true,
  reason: null,
  result: {
    incident_category: 'Performance / Latency',
    severity: 'HIGH',
    summary: 'Illustrative synthetic output from MockModelProvider for this incident.',
    probable_root_causes: [
      {
        cause: 'Illustrative synthetic hypothesis only',
        evidence:
          'Illustrative synthetic output from MockModelProvider: placeholder evidence only; no real model analysis was performed.',
        confidence: 'LOW',
      },
    ],
    diagnostic_steps: [
      'Illustrative synthetic output step: inspect read-only health and error-rate history.',
    ],
    recommended_actions: [
      'Illustrative synthetic output recommendation: compare configuration with the last known good revision.',
    ],
    missing_information: ['Verified telemetry, deployment history and change records.'],
    escalation_required: true,
    uncertainty_notes: [
      'Illustrative synthetic output; this is not real AI inference and must not be used as evaluation evidence.',
    ],
  },
};

export const UNAVAILABLE_TRIAGE: IncompleteTriageState = {
  status: 'unavailable',
  provider: 'unavailable',
  model: null,
  synthetic: false,
  reason: 'No trained model or verified inference endpoint is configured.',
  result: null,
};

export const FAILED_TRIAGE: IncompleteTriageState = {
  status: 'failed',
  provider: 'stub-qwen',
  model: 'qwen-triage-test',
  synthetic: false,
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
  raw_logs: null,
  status: 'open',
  created_at: '2026-12-17T10:15:00Z',
  updated_at: '2026-12-17T10:15:00Z',
  triage: UNAVAILABLE_TRIAGE,
};

export function makeIncident(overrides: Partial<Incident> = {}): Incident {
  return { ...BASE_INCIDENT, ...overrides };
}
