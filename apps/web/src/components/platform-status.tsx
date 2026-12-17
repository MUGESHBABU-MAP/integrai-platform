'use client';

import { useCallback, useEffect, useState } from 'react';

import { getApiBaseUrl } from '@/lib/env';
import { fetchReadiness, type ReadinessResult } from '@/lib/health';

type PlatformState = { phase: 'loading' } | { phase: 'settled'; result: ReadinessResult };

type Tone = 'ok' | 'warn' | 'bad' | 'neutral';

const TONES: Record<Tone, { badge: string; value: string; dot: string }> = {
  ok: {
    badge: 'border-signal-400/40 bg-signal-400/10 text-signal-300',
    value: 'text-signal-300',
    dot: 'bg-signal-300',
  },
  warn: {
    badge: 'border-amber-400/40 bg-amber-400/10 text-amber-200',
    value: 'text-amber-200',
    dot: 'bg-amber-300',
  },
  bad: {
    badge: 'border-rose-400/40 bg-rose-400/10 text-rose-200',
    value: 'text-rose-200',
    dot: 'bg-rose-300',
  },
  neutral: {
    badge: 'border-white/15 bg-white/5 text-slate-200',
    value: 'text-slate-200',
    dot: 'bg-slate-300',
  },
};

type DerivedStatus = {
  overall: { label: string; tone: Tone };
  summary: string;
  api: { label: string; tone: Tone };
  mongodb: { label: string; tone: Tone };
  requestId: string | null;
};

function deriveStatus(state: PlatformState): DerivedStatus {
  if (state.phase === 'loading') {
    return {
      overall: { label: 'Checking platform', tone: 'neutral' },
      summary: 'Checking the API and its MongoDB connection.',
      api: { label: 'Checking', tone: 'neutral' },
      mongodb: { label: 'Waiting on API', tone: 'neutral' },
      requestId: null,
    };
  }

  const { result } = state;

  if (result.state === 'ready') {
    return {
      overall: { label: 'Operational', tone: 'ok' },
      summary: 'The API and MongoDB are responding. AI model integration is still pending.',
      api: { label: 'Connected', tone: 'ok' },
      mongodb: { label: 'Ready', tone: 'ok' },
      requestId: result.requestId,
    };
  }

  if (result.state === 'degraded') {
    return {
      overall: { label: 'Degraded', tone: 'warn' },
      summary: 'The API is reachable, but its MongoDB dependency is not ready.',
      api: { label: 'Connected', tone: 'ok' },
      mongodb: { label: 'Unavailable', tone: 'bad' },
      requestId: result.requestId,
    };
  }

  if (result.reason === 'configuration') {
    return {
      overall: { label: 'Unavailable', tone: 'bad' },
      summary: 'The API URL is not configured correctly. Check NEXT_PUBLIC_API_BASE_URL.',
      api: { label: 'Not configured', tone: 'bad' },
      mongodb: { label: 'Unknown', tone: 'neutral' },
      requestId: null,
    };
  }

  if (result.reason === 'unexpected_response') {
    return {
      overall: { label: 'Unavailable', tone: 'bad' },
      summary: 'The API responded, but not with the expected readiness payload.',
      api: { label: 'Unexpected response', tone: 'bad' },
      mongodb: { label: 'Unknown', tone: 'neutral' },
      requestId: result.requestId,
    };
  }

  return {
    overall: { label: 'Unavailable', tone: 'bad' },
    summary:
      'The API could not be reached at the configured URL. Start the local stack and try again.',
    api: { label: 'Unreachable', tone: 'bad' },
    mongodb: { label: 'Unknown', tone: 'neutral' },
    requestId: null,
  };
}

export function PlatformStatus() {
  const [state, setState] = useState<PlatformState>({ phase: 'loading' });
  const [attempt, setAttempt] = useState(0);

  const retry = useCallback(() => {
    setState({ phase: 'loading' });
    setAttempt((value) => value + 1);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;

    const load = async () => {
      try {
        const baseUrl = getApiBaseUrl();
        const result = await fetchReadiness(baseUrl, { signal: controller.signal });
        if (active) {
          setState({ phase: 'settled', result });
        }
      } catch {
        if (active) {
          setState({
            phase: 'settled',
            result: { state: 'unavailable', requestId: null, reason: 'configuration' },
          });
        }
      }
    };

    void load();

    return () => {
      active = false;
      controller.abort();
    };
  }, [attempt]);

  const derived = deriveStatus(state);
  const isLoading = state.phase === 'loading';
  const overallTone = TONES[derived.overall.tone];

  const rows: Array<{
    label: string;
    description: string;
    value: string;
    tone: Tone;
  }> = [
    {
      label: 'API service',
      description: 'FastAPI process and readiness endpoint',
      value: derived.api.label,
      tone: derived.api.tone,
    },
    {
      label: 'MongoDB',
      description: 'Primary datastore connection',
      value: derived.mongodb.label,
      tone: derived.mongodb.tone,
    },
    {
      label: 'AI model',
      description: 'No trained model or verified endpoint yet',
      value: 'Pending',
      tone: 'warn',
    },
  ];

  const traceSuffix = derived.requestId ? ` · request ${derived.requestId.slice(0, 8)}` : '';

  return (
    <section id="platform-status" aria-labelledby="platform-status-title" className="scroll-mt-28">
      <div className="rounded-[1.75rem] border border-white/10 bg-white/[0.04] p-2 shadow-2xl shadow-black/30 backdrop-blur-sm">
        <div className="rounded-[1.35rem] border border-white/10 bg-ink-900/95 p-6 sm:p-7">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <p className="font-mono text-[10px] uppercase tracking-[0.22em] text-slate-400">
                Live foundation check
              </p>
              <h2 id="platform-status-title" className="mt-1.5 text-lg font-semibold text-white">
                Platform status
              </h2>
            </div>

            <span
              role="status"
              aria-live="polite"
              className={`inline-flex items-center gap-2 rounded-full border px-3 py-1 text-xs font-medium ${overallTone.badge}`}
            >
              {isLoading ? (
                <span
                  className="size-3 animate-spin rounded-full border-2 border-slate-500 border-t-slate-100"
                  aria-hidden="true"
                />
              ) : (
                <span className={`size-1.5 rounded-full ${overallTone.dot}`} aria-hidden="true" />
              )}
              {derived.overall.label}
            </span>
          </div>

          <p className="mt-3 text-sm leading-6 text-slate-400">{derived.summary}</p>

          <dl className="mt-5 divide-y divide-white/10 border-y border-white/10">
            {rows.map((row) => (
              <div key={row.label} className="flex items-center justify-between gap-4 py-3.5">
                <dt className="text-sm text-slate-200">
                  {row.label}
                  <span className="mt-0.5 block text-xs leading-5 text-slate-500">
                    {row.description}
                  </span>
                </dt>
                <dd className={`shrink-0 text-sm font-medium ${TONES[row.tone].value}`}>
                  {row.value}
                </dd>
              </div>
            ))}
          </dl>

          <div className="mt-5 flex flex-wrap items-center justify-between gap-3">
            <p className="font-mono text-[10px] leading-4 text-slate-500">
              GET /health/ready{traceSuffix}
            </p>

            {!isLoading && (
              <button
                type="button"
                onClick={retry}
                className="rounded-full border border-white/15 px-3.5 py-1.5 text-xs font-medium text-slate-200 transition-colors hover:border-white/30 hover:bg-white/5 hover:text-white"
              >
                {derived.overall.label === 'Operational' ? 'Refresh status' : 'Retry connection'}
              </button>
            )}
          </div>
        </div>
      </div>
    </section>
  );
}
