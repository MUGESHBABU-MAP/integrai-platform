'use client';

import Link from 'next/link';
import { useCallback, useEffect, useRef, useState } from 'react';

import { IncidentStatusBadge, SeverityBadge } from '@/components/incident-labels';
import { TriagePanel } from '@/components/triage-panel';
import { getApiBaseUrl } from '@/lib/env';
import {
  configurationFailure,
  fetchIncident,
  formatIncidentTimestamp,
  retriageIncident,
} from '@/lib/incidents';
import type { Incident, IncidentFailure } from '@/lib/incidents';

type DetailState =
  | { phase: 'loading' }
  | { phase: 'loaded'; incident: Incident }
  | { phase: 'error'; failure: IncidentFailure };

type RetriageState =
  | { phase: 'idle' }
  | { phase: 'running' }
  | { phase: 'success' }
  | { phase: 'error'; failure: IncidentFailure };

function RequestTrace({ requestId }: { requestId: string | null }) {
  if (!requestId) {
    return null;
  }
  return (
    <p className="mt-2 break-all font-mono text-[10px] text-current opacity-70">
      Request {requestId.slice(0, 8)}
    </p>
  );
}

function BackLink() {
  return (
    <Link
      href="/incidents"
      className="inline-flex items-center gap-2 text-sm font-medium text-signal-700 transition-colors hover:text-signal-600"
    >
      <span aria-hidden="true">←</span>
      Back to incidents
    </Link>
  );
}

type CopyStatus = 'idle' | 'copied' | 'failed';

function RawLogsPanel({ rawLogs }: { rawLogs: string }) {
  const [copyStatus, setCopyStatus] = useState<CopyStatus>('idle');
  const resetTimer = useRef<number | null>(null);
  const mounted = useRef(true);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      if (resetTimer.current !== null) {
        window.clearTimeout(resetTimer.current);
      }
    };
  }, []);

  const showCopyStatus = (status: Exclude<CopyStatus, 'idle'>) => {
    if (resetTimer.current !== null) {
      window.clearTimeout(resetTimer.current);
    }
    setCopyStatus(status);
    resetTimer.current = window.setTimeout(
      () => {
        setCopyStatus('idle');
        resetTimer.current = null;
      },
      status === 'copied' ? 2000 : 4000,
    );
  };

  const handleCopy = async () => {
    if (!navigator.clipboard?.writeText) {
      showCopyStatus('failed');
      return;
    }
    try {
      await navigator.clipboard.writeText(rawLogs);
      if (mounted.current) {
        showCopyStatus('copied');
      }
    } catch {
      if (mounted.current) {
        showCopyStatus('failed');
      }
    }
  };

  return (
    <section
      aria-labelledby="incident-raw-logs-title"
      className="mt-8 border-t border-ink-950/10 pt-6"
    >
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <h3
          id="incident-raw-logs-title"
          className="font-mono text-[10px] uppercase tracking-[0.16em] text-slate-500"
        >
          Raw logs
        </h3>
        <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1">
          <span
            role="status"
            aria-live="polite"
            className={
              copyStatus === 'idle'
                ? 'sr-only'
                : `text-xs ${
                    copyStatus === 'copied' ? 'font-medium text-signal-700' : 'text-rose-700'
                  }`
            }
          >
            {copyStatus === 'copied'
              ? 'Copied'
              : copyStatus === 'failed'
                ? 'Could not copy logs. Select the text and copy it manually.'
                : ''}
          </span>
          <button
            type="button"
            onClick={() => {
              void handleCopy();
            }}
            className="shrink-0 rounded-full border border-ink-950/15 px-3 py-1.5 text-xs font-medium text-slate-700 transition-colors hover:border-ink-950/30 hover:bg-white"
          >
            Copy logs
          </button>
        </div>
      </div>
      <pre className="mt-3 max-h-96 overflow-x-auto overflow-y-auto whitespace-pre-wrap [overflow-wrap:anywhere] rounded-xl border border-ink-950/10 bg-mist-50 p-4 font-mono text-xs leading-6 text-slate-800">
        {rawLogs}
      </pre>
    </section>
  );
}

export function IncidentDetail({ incidentId }: { incidentId: string }) {
  const [attempt, setAttempt] = useState(0);
  const [state, setState] = useState<DetailState>({ phase: 'loading' });
  const [retriageState, setRetriageState] = useState<RetriageState>({ phase: 'idle' });
  const retriagingRef = useRef(false);
  const mountedRef = useRef(true);

  const retry = useCallback(() => {
    setRetriageState({ phase: 'idle' });
    setState({ phase: 'loading' });
    setAttempt((value) => value + 1);
  }, []);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  const handleRetriage = useCallback(async () => {
    if (retriagingRef.current) {
      return;
    }
    retriagingRef.current = true;

    let baseUrl: string;
    try {
      baseUrl = getApiBaseUrl();
    } catch {
      retriagingRef.current = false;
      if (mountedRef.current) {
        setRetriageState({ phase: 'error', failure: configurationFailure() });
      }
      return;
    }

    setRetriageState({ phase: 'running' });
    try {
      const result = await retriageIncident(baseUrl, incidentId);
      if (!mountedRef.current) {
        return;
      }
      if (!result.ok) {
        setRetriageState({ phase: 'error', failure: result });
        return;
      }
      setState({ phase: 'loaded', incident: result.incident });
      setRetriageState({ phase: 'success' });
    } catch {
      if (mountedRef.current) {
        setRetriageState({ phase: 'error', failure: configurationFailure() });
      }
    } finally {
      retriagingRef.current = false;
    }
  }, [incidentId]);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;

    const load = async () => {
      try {
        const baseUrl = getApiBaseUrl();
        const result = await fetchIncident(baseUrl, incidentId, { signal: controller.signal });
        if (!active) {
          return;
        }
        if (result.ok) {
          setState({ phase: 'loaded', incident: result.incident });
        } else {
          setState({ phase: 'error', failure: result });
        }
      } catch {
        if (active) {
          setState({ phase: 'error', failure: configurationFailure() });
        }
      }
    };

    void load();

    return () => {
      active = false;
      controller.abort();
    };
  }, [attempt, incidentId]);

  if (state.phase === 'loading') {
    return (
      <div>
        <BackLink />
        <div
          role="status"
          aria-live="polite"
          className="mt-6 rounded-2xl border border-ink-950/10 bg-white px-4 py-12 text-center text-sm text-slate-600 shadow-[0_1px_0_rgba(7,16,25,0.04)]"
        >
          <span
            className="mx-auto mb-3 block size-5 animate-spin rounded-full border-2 border-slate-300 border-t-signal-600"
            aria-hidden="true"
          />
          Loading incident…
        </div>
      </div>
    );
  }

  if (state.phase === 'error') {
    const isNotFound = state.failure.kind === 'not_found';
    return (
      <div>
        <BackLink />
        <div
          role="alert"
          className={`mt-6 rounded-2xl border p-6 sm:p-8 ${
            isNotFound
              ? 'border-amber-600/25 bg-amber-50 text-amber-900'
              : 'border-rose-300 bg-rose-50 text-rose-900'
          }`}
        >
          <h2 className="text-xl font-semibold">
            {isNotFound ? 'Incident not found' : 'Incident could not be loaded'}
          </h2>
          <p className="mt-2 max-w-2xl text-sm leading-6">
            {isNotFound
              ? 'This incident does not exist in the current workspace tenant, or it was removed. Check the link and try again.'
              : state.failure.message}
          </p>
          <RequestTrace requestId={state.failure.requestId} />
          {isNotFound ? (
            <Link
              href="/incidents"
              className="mt-4 inline-flex rounded-full border border-amber-700/25 bg-white px-4 py-2 text-xs font-semibold text-amber-900 transition-colors hover:bg-amber-100"
            >
              Return to incidents
            </Link>
          ) : (
            <button
              type="button"
              onClick={retry}
              className="mt-4 rounded-full border border-rose-300 bg-white px-4 py-2 text-xs font-semibold text-rose-900 transition-colors hover:bg-rose-100"
            >
              Retry loading incident
            </button>
          )}
        </div>
      </div>
    );
  }

  const { incident } = state;

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <BackLink />
        <button
          type="button"
          onClick={retry}
          className="rounded-full border border-ink-950/15 px-3.5 py-1.5 text-xs font-medium text-slate-700 transition-colors hover:border-ink-950/30 hover:bg-white"
        >
          Refresh incident
        </button>
      </div>

      <div className="mt-6 space-y-6">
        <article className="min-w-0 rounded-2xl border border-ink-950/10 bg-white p-6 shadow-[0_1px_0_rgba(7,16,25,0.04)] sm:p-7">
          <div className="flex flex-wrap items-center gap-2">
            <SeverityBadge severity={incident.severity} />
            <IncidentStatusBadge status={incident.status} />
            <span className="max-w-full break-words rounded-full border border-ink-950/10 bg-mist-50 px-2.5 py-1 text-xs font-medium text-slate-700">
              {incident.category}
            </span>
          </div>

          <h2 className="mt-4 break-words font-display text-3xl leading-tight tracking-[-0.02em] text-ink-950">
            {incident.title}
          </h2>
          <p className="mt-4 break-words whitespace-pre-wrap text-sm leading-7 text-slate-700">
            {incident.description}
          </p>

          <dl className="mt-8 grid gap-5 border-t border-ink-950/10 pt-6 text-sm sm:grid-cols-2 lg:grid-cols-3">
            <div className="min-w-0">
              <dt className="font-mono text-[10px] uppercase tracking-[0.16em] text-slate-500">
                Category
              </dt>
              <dd className="mt-1 break-words font-medium text-ink-950">{incident.category}</dd>
            </div>
            <div className="min-w-0">
              <dt className="font-mono text-[10px] uppercase tracking-[0.16em] text-slate-500">
                Service / source system
              </dt>
              <dd className="mt-1 break-words font-medium text-ink-950">
                {incident.service ?? 'Not provided'}
              </dd>
            </div>
            <div className="min-w-0">
              <dt className="font-mono text-[10px] uppercase tracking-[0.16em] text-slate-500">
                Environment
              </dt>
              <dd className="mt-1 break-words font-medium text-ink-950">
                {incident.environment ?? 'Not provided'}
              </dd>
            </div>
            <div className="min-w-0">
              <dt className="font-mono text-[10px] uppercase tracking-[0.16em] text-slate-500">
                Created
              </dt>
              <dd className="mt-1 break-words text-slate-700">
                <time dateTime={incident.created_at}>
                  {formatIncidentTimestamp(incident.created_at)}
                </time>
              </dd>
            </div>
            <div className="min-w-0">
              <dt className="font-mono text-[10px] uppercase tracking-[0.16em] text-slate-500">
                Updated
              </dt>
              <dd className="mt-1 break-words text-slate-700">
                <time dateTime={incident.updated_at}>
                  {formatIncidentTimestamp(incident.updated_at)}
                </time>
              </dd>
            </div>
            <div className="min-w-0">
              <dt className="font-mono text-[10px] uppercase tracking-[0.16em] text-slate-500">
                Incident ID
              </dt>
              <dd className="mt-1 break-all font-mono text-xs text-slate-600">{incident.id}</dd>
            </div>
          </dl>

          {incident.raw_logs && <RawLogsPanel rawLogs={incident.raw_logs} />}
        </article>

        <TriagePanel
          triage={incident.triage}
          onRetriage={() => {
            void handleRetriage();
          }}
          retriaging={retriageState.phase === 'running'}
          retriageFailure={retriageState.phase === 'error' ? retriageState.failure : null}
          retriageSucceeded={retriageState.phase === 'success'}
        />
      </div>
    </div>
  );
}
