'use client';

import Link from 'next/link';
import { type FormEvent, useCallback, useEffect, useState } from 'react';

import {
  IncidentStatusBadge,
  SeverityBadge,
  SyntheticOutputBadge,
  TriageStatusBadge,
} from '@/components/incident-labels';
import { getApiBaseUrl } from '@/lib/env';
import {
  configurationFailure,
  createIncident,
  fetchIncidents,
  formatIncidentTimestamp,
  SEVERITIES,
  toIncidentPayload,
  validateIncidentForm,
} from '@/lib/incidents';
import type { FieldErrors, Incident, IncidentFailure, IncidentFormValues } from '@/lib/incidents';

const EMPTY_FORM: IncidentFormValues = {
  title: '',
  description: '',
  category: '',
  severity: 'HIGH',
  service: '',
  environment: '',
  raw_logs: '',
};

type ListState =
  | { phase: 'loading' }
  | { phase: 'loaded'; incidents: Incident[]; total: number }
  | { phase: 'error'; failure: IncidentFailure };

type SubmitState =
  | { phase: 'idle' }
  | { phase: 'submitting' }
  | { phase: 'success'; incident: Incident }
  | { phase: 'error'; failure: IncidentFailure };

function fieldClass(hasError: boolean): string {
  return `mt-1.5 w-full rounded-xl border bg-white px-3.5 py-2.5 text-sm text-ink-950 shadow-sm outline-none transition-colors placeholder:text-slate-400 focus:border-signal-500 focus:ring-2 focus:ring-signal-500/20 disabled:cursor-not-allowed disabled:bg-slate-50 ${
    hasError ? 'border-rose-400' : 'border-ink-950/15'
  }`;
}

function FieldError({ id, message }: { id: string; message?: string }) {
  if (!message) {
    return null;
  }
  return (
    <p id={id} className="mt-1.5 text-xs leading-5 text-rose-700">
      {message}
    </p>
  );
}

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

export function IncidentWorkspace() {
  const [listAttempt, setListAttempt] = useState(0);
  const [listState, setListState] = useState<ListState>({ phase: 'loading' });
  const [form, setForm] = useState<IncidentFormValues>(EMPTY_FORM);
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({});
  const [submitState, setSubmitState] = useState<SubmitState>({ phase: 'idle' });

  const reloadIncidents = useCallback(() => {
    setListState({ phase: 'loading' });
    setListAttempt((value) => value + 1);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;

    const load = async () => {
      try {
        const baseUrl = getApiBaseUrl();
        const result = await fetchIncidents(baseUrl, { signal: controller.signal });
        if (!active) {
          return;
        }
        if (result.ok) {
          setListState({ phase: 'loaded', incidents: result.items, total: result.total });
        } else {
          setListState({ phase: 'error', failure: result });
        }
      } catch {
        if (active) {
          setListState({ phase: 'error', failure: configurationFailure() });
        }
      }
    };

    void load();

    return () => {
      active = false;
      controller.abort();
    };
  }, [listAttempt]);

  const updateField = (field: keyof IncidentFormValues, value: string) => {
    setForm((previous) => ({ ...previous, [field]: value }));
    setFieldErrors((previous) => {
      if (previous[field] === undefined) {
        return previous;
      }
      const next = { ...previous };
      delete next[field];
      return next;
    });
    if (submitState.phase === 'error') {
      setSubmitState({ phase: 'idle' });
    }
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();

    const errors = validateIncidentForm(form);
    setFieldErrors(errors);
    if (Object.keys(errors).length > 0) {
      setSubmitState({ phase: 'idle' });
      return;
    }

    const payload = toIncidentPayload(form);
    if (!payload) {
      return;
    }

    let baseUrl: string;
    try {
      baseUrl = getApiBaseUrl();
    } catch {
      setSubmitState({ phase: 'error', failure: configurationFailure() });
      return;
    }

    setSubmitState({ phase: 'submitting' });
    const result = await createIncident(baseUrl, payload);

    if (!result.ok) {
      if (result.kind === 'validation') {
        setFieldErrors(result.fieldErrors);
      }
      setSubmitState({ phase: 'error', failure: result });
      return;
    }

    const createdIncident = result.incident;
    setForm(EMPTY_FORM);
    setFieldErrors({});
    setSubmitState({ phase: 'success', incident: createdIncident });
    setListState((previous) => {
      if (previous.phase !== 'loaded') {
        return { phase: 'loaded', incidents: [createdIncident], total: 1 };
      }
      const alreadyPresent = previous.incidents.some((item) => item.id === createdIncident.id);
      if (alreadyPresent) {
        return previous;
      }
      return {
        phase: 'loaded',
        incidents: [createdIncident, ...previous.incidents],
        total: previous.total + 1,
      };
    });
  };

  const isSubmitting = submitState.phase === 'submitting';

  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,0.95fr)_minmax(0,1.05fr)] lg:items-start">
      <section
        aria-labelledby="submit-incident-title"
        className="rounded-2xl border border-ink-950/10 bg-white p-6 shadow-[0_1px_0_rgba(7,16,25,0.04)] sm:p-7"
      >
        <p className="font-mono text-[10px] uppercase tracking-[0.2em] text-signal-700">
          New report
        </p>
        <h2 id="submit-incident-title" className="mt-1.5 text-xl font-semibold text-ink-950">
          Submit an incident
        </h2>
        <p className="mt-3 text-sm leading-6 text-slate-600">
          Capture the facts responders need. The incident is stored with an explicit triage state;
          any output comes from the configured provider and synthetic demo output is always
          labelled.
        </p>

        <form noValidate onSubmit={handleSubmit} className="mt-6">
          <fieldset disabled={isSubmitting} className="space-y-5 border-0 p-0">
            <legend className="sr-only">Incident details</legend>

            <div>
              <label htmlFor="incident-title" className="block text-sm font-medium text-ink-950">
                Title
              </label>
              <input
                id="incident-title"
                name="title"
                type="text"
                required
                maxLength={160}
                value={form.title}
                onChange={(event) => updateField('title', event.target.value)}
                aria-invalid={fieldErrors.title ? true : undefined}
                aria-describedby={fieldErrors.title ? 'incident-title-error' : undefined}
                placeholder="e.g. Checkout API latency spike after deployment"
                className={fieldClass(Boolean(fieldErrors.title))}
              />
              <FieldError id="incident-title-error" message={fieldErrors.title} />
            </div>

            <div>
              <label
                htmlFor="incident-description"
                className="block text-sm font-medium text-ink-950"
              >
                Description
              </label>
              <textarea
                id="incident-description"
                name="description"
                required
                rows={6}
                maxLength={10000}
                value={form.description}
                onChange={(event) => updateField('description', event.target.value)}
                aria-invalid={fieldErrors.description ? true : undefined}
                aria-describedby={
                  fieldErrors.description ? 'incident-description-error' : undefined
                }
                placeholder="What failed, when it started and what evidence is available."
                className={`${fieldClass(Boolean(fieldErrors.description))} resize-y`}
              />
              <FieldError id="incident-description-error" message={fieldErrors.description} />
            </div>

            <div className="grid gap-5 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="incident-category"
                  className="block text-sm font-medium text-ink-950"
                >
                  Category
                </label>
                <input
                  id="incident-category"
                  name="category"
                  type="text"
                  required
                  maxLength={100}
                  value={form.category}
                  onChange={(event) => updateField('category', event.target.value)}
                  aria-invalid={fieldErrors.category ? true : undefined}
                  aria-describedby={fieldErrors.category ? 'incident-category-error' : undefined}
                  placeholder="e.g. Performance / Latency"
                  className={fieldClass(Boolean(fieldErrors.category))}
                />
                <FieldError id="incident-category-error" message={fieldErrors.category} />
              </div>

              <div>
                <label
                  htmlFor="incident-severity"
                  className="block text-sm font-medium text-ink-950"
                >
                  Severity
                </label>
                <select
                  id="incident-severity"
                  name="severity"
                  value={form.severity}
                  onChange={(event) => updateField('severity', event.target.value)}
                  aria-invalid={fieldErrors.severity ? true : undefined}
                  aria-describedby={fieldErrors.severity ? 'incident-severity-error' : undefined}
                  className={fieldClass(Boolean(fieldErrors.severity))}
                >
                  {SEVERITIES.map((severity) => (
                    <option key={severity} value={severity}>
                      {severity}
                    </option>
                  ))}
                </select>
                <FieldError id="incident-severity-error" message={fieldErrors.severity} />
              </div>
            </div>

            <div className="grid gap-5 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="incident-service"
                  className="block text-sm font-medium text-ink-950"
                >
                  Service / source system{' '}
                  <span className="font-normal text-slate-500">(optional)</span>
                </label>
                <input
                  id="incident-service"
                  name="service"
                  type="text"
                  maxLength={120}
                  value={form.service}
                  onChange={(event) => updateField('service', event.target.value)}
                  aria-invalid={fieldErrors.service ? true : undefined}
                  aria-describedby={fieldErrors.service ? 'incident-service-error' : undefined}
                  placeholder="e.g. checkout-api or SAP S/4HANA"
                  className={fieldClass(Boolean(fieldErrors.service))}
                />
                <FieldError id="incident-service-error" message={fieldErrors.service} />
              </div>

              <div>
                <label
                  htmlFor="incident-environment"
                  className="block text-sm font-medium text-ink-950"
                >
                  Environment <span className="font-normal text-slate-500">(optional)</span>
                </label>
                <input
                  id="incident-environment"
                  name="environment"
                  type="text"
                  maxLength={120}
                  value={form.environment}
                  onChange={(event) => updateField('environment', event.target.value)}
                  aria-invalid={fieldErrors.environment ? true : undefined}
                  aria-describedby={
                    fieldErrors.environment ? 'incident-environment-error' : undefined
                  }
                  placeholder="e.g. production"
                  className={fieldClass(Boolean(fieldErrors.environment))}
                />
                <FieldError id="incident-environment-error" message={fieldErrors.environment} />
              </div>
            </div>

            <div>
              <label htmlFor="incident-raw-logs" className="block text-sm font-medium text-ink-950">
                Raw logs <span className="font-normal text-slate-500">(optional)</span>
              </label>
              <textarea
                id="incident-raw-logs"
                name="raw_logs"
                rows={7}
                maxLength={20000}
                value={form.raw_logs}
                onChange={(event) => updateField('raw_logs', event.target.value)}
                aria-invalid={fieldErrors.raw_logs ? true : undefined}
                aria-describedby={fieldErrors.raw_logs ? 'incident-raw-logs-error' : undefined}
                placeholder="Paste relevant log lines or integration error messages, including timestamps if available."
                className={`${fieldClass(Boolean(fieldErrors.raw_logs))} resize-y font-mono text-xs`}
              />
              <FieldError id="incident-raw-logs-error" message={fieldErrors.raw_logs} />
            </div>
          </fieldset>

          {submitState.phase === 'error' && (
            <div
              role="alert"
              className="mt-5 rounded-xl border border-rose-300 bg-rose-50 px-4 py-3.5 text-sm leading-6 text-rose-900"
            >
              <p className="font-semibold">Incident was not submitted.</p>
              <p className="mt-1">{submitState.failure.message}</p>
              <RequestTrace requestId={submitState.failure.requestId} />
            </div>
          )}

          {submitState.phase === 'success' && (
            <div
              role="status"
              className="mb-5 rounded-xl border border-signal-600/25 bg-signal-50 px-4 py-3.5 text-sm leading-6 text-signal-700"
            >
              <p className="font-semibold">Incident submitted.</p>
              <p className="mt-1">
                <Link
                  href={`/incidents/${submitState.incident.id}`}
                  className="font-semibold underline decoration-signal-600/40 underline-offset-2 hover:decoration-signal-700"
                >
                  {submitState.incident.title}
                </Link>{' '}
                was stored with triage status{' '}
                <span className="font-semibold">{submitState.incident.triage.status}</span>.
              </p>
            </div>
          )}

          <button
            type="submit"
            disabled={isSubmitting}
            className="mt-5 inline-flex w-full items-center justify-center rounded-full bg-ink-950 px-5 py-3 text-sm font-semibold text-white transition-colors hover:bg-ink-800 disabled:cursor-not-allowed disabled:bg-slate-400"
          >
            {isSubmitting ? 'Submitting…' : 'Submit incident'}
          </button>
        </form>
      </section>

      <section
        aria-labelledby="incident-list-title"
        className="rounded-2xl border border-ink-950/10 bg-white p-6 shadow-[0_1px_0_rgba(7,16,25,0.04)] sm:p-7"
      >
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <p className="font-mono text-[10px] uppercase tracking-[0.2em] text-signal-700">
              Local workspace
            </p>
            <h2 id="incident-list-title" className="mt-1.5 text-xl font-semibold text-ink-950">
              Recorded incidents
            </h2>
            <p className="mt-2 text-sm leading-6 text-slate-600">
              Newest first, scoped to this deployment&apos;s configured workspace tenant.
            </p>
          </div>
          <button
            type="button"
            onClick={reloadIncidents}
            disabled={listState.phase === 'loading'}
            className="rounded-full border border-ink-950/15 px-3.5 py-1.5 text-xs font-medium text-slate-700 transition-colors hover:border-ink-950/30 hover:bg-mist-50 disabled:cursor-not-allowed disabled:opacity-50"
          >
            Refresh
          </button>
        </div>

        <div className="mt-6">
          {listState.phase === 'loading' && (
            <div
              role="status"
              aria-live="polite"
              className="rounded-xl border border-ink-950/10 bg-mist-50 px-4 py-8 text-center text-sm text-slate-600"
            >
              <span
                className="mx-auto mb-3 block size-5 animate-spin rounded-full border-2 border-slate-300 border-t-signal-600"
                aria-hidden="true"
              />
              Loading incidents…
            </div>
          )}

          {listState.phase === 'error' && (
            <div
              role="alert"
              className="rounded-xl border border-rose-300 bg-rose-50 px-4 py-4 text-sm leading-6 text-rose-900"
            >
              <h3 className="font-semibold">Incidents could not be loaded</h3>
              <p className="mt-1">{listState.failure.message}</p>
              <RequestTrace requestId={listState.failure.requestId} />
              <button
                type="button"
                onClick={reloadIncidents}
                className="mt-3 rounded-full border border-rose-300 bg-white px-3.5 py-1.5 text-xs font-semibold text-rose-900 transition-colors hover:bg-rose-100"
              >
                Retry loading incidents
              </button>
            </div>
          )}

          {listState.phase === 'loaded' && listState.incidents.length === 0 && (
            <div
              role="status"
              className="rounded-xl border border-dashed border-ink-950/15 bg-mist-50 px-4 py-10 text-center"
            >
              <h3 className="text-sm font-semibold text-ink-950">No incidents recorded yet</h3>
              <p className="mx-auto mt-2 max-w-sm text-sm leading-6 text-slate-600">
                Submit the first incident using the form. It will appear here with its severity,
                category and triage state.
              </p>
            </div>
          )}

          {listState.phase === 'loaded' && listState.incidents.length > 0 && (
            <>
              <p className="mb-3 font-mono text-[10px] uppercase tracking-[0.16em] text-slate-500">
                {listState.total} {listState.total === 1 ? 'incident' : 'incidents'}
              </p>
              <ul className="space-y-3">
                {listState.incidents.map((incident) => (
                  <li key={incident.id}>
                    <article className="rounded-xl border border-ink-950/10 bg-white p-4 transition-colors hover:border-signal-500/40">
                      <div className="flex flex-wrap items-center gap-2">
                        <SeverityBadge severity={incident.severity} />
                        <IncidentStatusBadge status={incident.status} />
                        <TriageStatusBadge status={incident.triage.status} />
                        {incident.triage.synthetic && <SyntheticOutputBadge />}
                        <span className="text-xs text-slate-500">{incident.category}</span>
                      </div>
                      <h3 className="mt-3 text-base font-semibold leading-6 text-ink-950">
                        <Link
                          href={`/incidents/${incident.id}`}
                          className="hover:text-signal-700 hover:underline hover:underline-offset-2"
                        >
                          {incident.title}
                        </Link>
                      </h3>
                      <p className="mt-1.5 line-clamp-2 text-sm leading-6 text-slate-600">
                        {incident.description}
                      </p>
                      <div className="mt-3 flex flex-wrap items-center justify-between gap-3 border-t border-ink-950/5 pt-3">
                        <p className="text-xs text-slate-500">
                          <time dateTime={incident.created_at}>
                            {formatIncidentTimestamp(incident.created_at)}
                          </time>
                          {incident.service ? ` · ${incident.service}` : ''}
                          {incident.environment ? ` · ${incident.environment}` : ''}
                        </p>
                        <Link
                          href={`/incidents/${incident.id}`}
                          className="text-xs font-semibold text-signal-700 hover:text-signal-700 hover:underline hover:underline-offset-2"
                          aria-label={`View details for ${incident.title}`}
                        >
                          View details
                        </Link>
                      </div>
                    </article>
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>
      </section>
    </div>
  );
}
