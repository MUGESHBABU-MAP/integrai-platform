import { TriageStatusBadge } from '@/components/incident-labels';
import type { Confidence, TriageResult, TriageState } from '@/lib/incidents';

const CONFIDENCE_STYLES: Record<Confidence, string> = {
  LOW: 'border-slate-300 bg-slate-100 text-slate-700',
  MEDIUM: 'border-amber-300 bg-amber-50 text-amber-800',
  HIGH: 'border-signal-600/25 bg-signal-50 text-signal-700',
};

function EmptyBlock({ children }: { children: string }) {
  return (
    <p className="mt-3 rounded-xl border border-dashed border-ink-950/15 bg-mist-50/60 px-4 py-3 text-sm text-slate-500">
      {children}
    </p>
  );
}

function SummaryList({
  items,
  emptyMessage,
  tone = 'neutral',
}: {
  items: readonly string[];
  emptyMessage: string;
  tone?: 'neutral' | 'warning';
}) {
  if (items.length === 0) {
    return <EmptyBlock>{emptyMessage}</EmptyBlock>;
  }

  return (
    <ul className="mt-3 space-y-2.5 text-sm leading-6 text-slate-700">
      {items.map((item, index) => (
        <li key={`${index}-${item}`} className="flex gap-3">
          <span
            className={`mt-2 size-1.5 shrink-0 rounded-full ${
              tone === 'warning' ? 'bg-amber-500' : 'bg-signal-500'
            }`}
            aria-hidden="true"
          />
          <span>{item}</span>
        </li>
      ))}
    </ul>
  );
}

function CompletedResult({ result }: { result: TriageResult }) {
  return (
    <div className="mt-7 space-y-7">
      <section aria-labelledby="root-causes-title">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 id="root-causes-title" className="text-base font-semibold text-ink-950">
            Probable root causes
          </h3>
          <span className="font-mono text-[10px] uppercase tracking-[0.16em] text-slate-400">
            {result.probable_root_causes.length} hypothes
            {result.probable_root_causes.length === 1 ? 'is' : 'es'}
          </span>
        </div>

        {result.probable_root_causes.length === 0 ? (
          <EmptyBlock>No probable root causes were returned.</EmptyBlock>
        ) : (
          <ol className="mt-3 space-y-3">
            {result.probable_root_causes.map((rootCause, index) => (
              <li
                key={`${index}-${rootCause.cause}`}
                className="rounded-xl border border-ink-950/10 bg-mist-50/60 p-4"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <p className="font-medium leading-6 text-ink-950">{rootCause.cause}</p>
                  <span
                    className={`inline-flex shrink-0 rounded-full border px-2.5 py-1 text-[10px] font-semibold uppercase tracking-[0.14em] ${CONFIDENCE_STYLES[rootCause.confidence]}`}
                  >
                    {rootCause.confidence} confidence
                  </span>
                </div>
                <p className="mt-3 rounded-lg border border-ink-950/5 bg-white px-3.5 py-3 text-sm leading-6 text-slate-700">
                  <span className="font-semibold text-ink-950">Evidence: </span>
                  {rootCause.evidence}
                </p>
              </li>
            ))}
          </ol>
        )}
      </section>

      <div className="grid gap-7 md:grid-cols-2">
        <section aria-labelledby="diagnostic-steps-title">
          <h3 id="diagnostic-steps-title" className="text-base font-semibold text-ink-950">
            Diagnostic steps
          </h3>
          {result.diagnostic_steps.length === 0 ? (
            <EmptyBlock>No diagnostic steps were returned.</EmptyBlock>
          ) : (
            <ol className="mt-3 space-y-2.5 text-sm leading-6 text-slate-700">
              {result.diagnostic_steps.map((step, index) => (
                <li key={`${index}-${step}`} className="flex gap-3">
                  <span className="mt-0.5 shrink-0 font-mono text-xs text-slate-400">
                    {String(index + 1).padStart(2, '0')}
                  </span>
                  <span>{step}</span>
                </li>
              ))}
            </ol>
          )}
        </section>

        <section aria-labelledby="recommended-actions-title">
          <h3 id="recommended-actions-title" className="text-base font-semibold text-ink-950">
            Recommended actions
          </h3>
          <p className="mt-1 text-xs text-slate-500">
            Advisory only. Review and verify before acting.
          </p>
          <SummaryList
            items={result.recommended_actions}
            emptyMessage="No recommended actions were returned."
          />
        </section>

        <section aria-labelledby="missing-information-title">
          <h3 id="missing-information-title" className="text-base font-semibold text-ink-950">
            Missing information
          </h3>
          <SummaryList
            items={result.missing_information}
            emptyMessage="No missing information was reported."
            tone="warning"
          />
        </section>

        <section aria-labelledby="uncertainty-notes-title">
          <h3 id="uncertainty-notes-title" className="text-base font-semibold text-ink-950">
            Uncertainty notes
          </h3>
          <SummaryList
            items={result.uncertainty_notes}
            emptyMessage="No uncertainty notes were reported."
          />
        </section>
      </div>
    </div>
  );
}

export function TriagePanel({ triage }: { triage: TriageState }) {
  const description =
    triage.status === 'completed'
      ? 'Structured triage returned by the configured model provider. Treat every hypothesis as advisory and verify it against the incident evidence.'
      : triage.status === 'unavailable'
        ? 'No AI analysis was generated for this incident. The incident record was stored without model output.'
        : 'The model provider failed to produce structured triage. The incident record is intact, but no analysis is available.';

  return (
    <section
      aria-labelledby="triage-panel-title"
      className="rounded-2xl border border-ink-950/10 bg-white p-6 shadow-[0_1px_0_rgba(7,16,25,0.04)] sm:p-7"
    >
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="font-mono text-[10px] uppercase tracking-[0.2em] text-slate-500">
            Model-backed analysis
          </p>
          <h2 id="triage-panel-title" className="mt-1.5 text-xl font-semibold text-ink-950">
            AI triage
          </h2>
        </div>
        <TriageStatusBadge status={triage.status} />
      </div>

      <p className="mt-3 text-sm leading-6 text-slate-600">{description}</p>

      <dl className="mt-5 grid gap-4 rounded-xl border border-ink-950/10 bg-mist-50/60 px-4 py-3.5 text-sm sm:grid-cols-2">
        <div>
          <dt className="font-mono text-[10px] uppercase tracking-[0.16em] text-slate-500">
            Provider
          </dt>
          <dd className="mt-1 font-medium text-ink-950">{triage.provider}</dd>
        </div>
        <div>
          <dt className="font-mono text-[10px] uppercase tracking-[0.16em] text-slate-500">
            Model
          </dt>
          <dd className="mt-1 font-medium text-ink-950">{triage.model ?? 'Not reported'}</dd>
        </div>
      </dl>

      {triage.status === 'unavailable' && (
        <div className="mt-6 rounded-xl border border-amber-600/20 bg-amber-50/70 p-4">
          <h3 className="text-sm font-semibold text-amber-900">Why triage is unavailable</h3>
          <p className="mt-1.5 text-sm leading-6 text-amber-900/80">
            {triage.reason ?? 'No trained model or verified inference endpoint is configured.'}
          </p>
        </div>
      )}

      {triage.status === 'failed' && (
        <div className="mt-6 rounded-xl border border-rose-600/20 bg-rose-50/70 p-4">
          <h3 className="text-sm font-semibold text-rose-900">Why triage failed</h3>
          <p className="mt-1.5 text-sm leading-6 text-rose-900/80">
            {triage.reason ?? 'The model provider could not complete triage for this incident.'}
          </p>
        </div>
      )}

      {triage.status === 'completed' && <CompletedResult result={triage.result} />}
    </section>
  );
}
