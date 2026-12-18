import Link from 'next/link';

import { Brand } from '@/components/brand';
import { CapabilityCard } from '@/components/capability-card';
import { PlatformStatus } from '@/components/platform-status';
import { SectionIntro } from '@/components/section-intro';
import { SiteHeader } from '@/components/site-header';

const capabilities = [
  {
    number: '01',
    title: 'Understand the failure',
    description:
      'Bring infrastructure and application logs into one incident view, aligned to a timeline and grounded in the evidence that is actually present.',
    deliverables: [
      'Log and evidence intake',
      'Timeline and context assembly',
      'Explicit evidence-gap detection',
    ],
  },
  {
    number: '02',
    title: 'Classify and assess',
    description:
      'Identify the incident type and assess severity consistently, so responders can prioritise without losing the nuance behind an edge case.',
    deliverables: ['Incident classification', 'Severity assessment'],
  },
  {
    number: '03',
    title: 'Reason about cause, carefully',
    description:
      'Surface probable root causes with supporting evidence, competing hypotheses and a clear signal when the available data is not enough.',
    deliverables: ['Probable cause hypotheses', 'Confidence and missing-evidence signals'],
  },
  {
    number: '04',
    title: 'Recommend and report',
    description:
      'Suggest safe diagnostic steps and turn the investigation into a structured incident report that a team can review, share and act on.',
    deliverables: ['Safe diagnostic recommendations', 'Structured incident reports'],
  },
] as const;

const audiences = [
  'Enterprise IT operations',
  'DevOps and SRE',
  'Software engineering',
  'SAP and integration teams',
  'Managed service providers',
] as const;

const principles = [
  {
    title: 'Tenant isolation by design',
    description:
      'Every incident record carries a server-assigned tenant identifier, and repositories always filter by tenant. The current local workspace is a temporary pre-authentication arrangement, not customer authentication or RBAC.',
  },
  {
    title: 'Uncertainty stays visible',
    description:
      'Structured triage separates probable causes from supporting evidence and names missing information and uncertainty. When no model is available, the API says so instead of guessing.',
  },
  {
    title: 'Safe by default',
    description:
      'Diagnostic suggestions will be treated as high-risk output: constrained, reviewed against a safety rubric and never executed automatically.',
  },
  {
    title: 'Operable from day one',
    description:
      'The foundation already ships structured JSON logs, request correlation, safe error envelopes and separate liveness and readiness checks.',
  },
] as const;

const plannedModelPath = [
  '01 · Grounded incident evidence',
  '02 · Specialised model · Adaption Labs',
  '03 · Reviewed, structured output',
] as const;

type StatusTone = 'built' | 'planned' | 'pending';

type StatusColumnProps = {
  title: string;
  badge: string;
  description: string;
  items: readonly string[];
  tone: StatusTone;
};

const STATUS_COLUMN_STYLES: Record<StatusTone, { panel: string; badge: string; icon: string }> = {
  built: {
    panel: 'border-signal-600/20 bg-white',
    badge: 'border-signal-600/20 bg-signal-50 text-signal-700',
    icon: 'text-signal-600',
  },
  planned: {
    panel: 'border-amber-600/20 bg-white',
    badge: 'border-amber-600/20 bg-amber-50 text-amber-800',
    icon: 'text-amber-600',
  },
  pending: {
    panel: 'border-ink-950/10 bg-white/60',
    badge: 'border-slate-300 bg-white text-slate-600',
    icon: 'text-slate-400',
  },
};

function ArrowDownIcon() {
  return (
    <svg
      viewBox="0 0 16 16"
      className="size-4"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M8 3v10m0 0 4-4m-4 4L4 9" />
    </svg>
  );
}

function CheckIcon({ className = 'size-4' }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 16 16"
      className={className}
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="m3 8.5 3.2 3.2L13 4.8" />
    </svg>
  );
}

function ClockIcon({ className = 'size-4' }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 16 16"
      className={className}
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <circle cx="8" cy="8" r="5.5" />
      <path d="M8 4.8V8l2.2 1.4" />
    </svg>
  );
}

function MinusIcon({ className = 'size-4' }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 16 16"
      className={className}
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      aria-hidden="true"
    >
      <path d="M3.5 8h9" />
    </svg>
  );
}

function StatusColumn({ title, badge, description, items, tone }: StatusColumnProps) {
  const styles = STATUS_COLUMN_STYLES[tone];

  return (
    <article className={`flex h-full flex-col rounded-2xl border p-6 sm:p-7 ${styles.panel}`}>
      <div className="flex items-start justify-between gap-3">
        <h3 className="text-lg font-semibold tracking-[-0.01em] text-ink-950">{title}</h3>
        <span
          className={`shrink-0 rounded-full border px-2.5 py-1 text-[10px] font-semibold uppercase tracking-[0.14em] ${styles.badge}`}
        >
          {badge}
        </span>
      </div>
      <p className="mt-3 text-sm leading-6 text-slate-600">{description}</p>

      <ul className="mt-6 space-y-3 border-t border-ink-950/10 pt-5 text-sm leading-6 text-slate-700">
        {items.map((item) => (
          <li key={item} className="flex gap-3">
            <span className={`mt-1 shrink-0 ${styles.icon}`}>
              {tone === 'built' ? (
                <CheckIcon />
              ) : tone === 'planned' ? (
                <ClockIcon />
              ) : (
                <MinusIcon />
              )}
            </span>
            <span>{item}</span>
          </li>
        ))}
      </ul>
    </article>
  );
}

export default function HomePage() {
  return (
    <div id="top" className="min-h-screen bg-mist-50 text-ink-950">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[60] focus:rounded-full focus:bg-signal-400 focus:px-4 focus:py-2 focus:text-sm focus:font-semibold focus:text-ink-950"
      >
        Skip to content
      </a>

      <SiteHeader />

      <main id="main-content">
        <section className="relative overflow-hidden bg-ink-950 text-white">
          <div
            className="hero-grid pointer-events-none absolute inset-0 opacity-80"
            aria-hidden="true"
          />
          <div
            className="pointer-events-none absolute -top-40 right-[-12rem] size-[36rem] rounded-full bg-signal-500/15 blur-3xl"
            aria-hidden="true"
          />
          <div
            className="pointer-events-none absolute bottom-[-16rem] left-[8%] size-[30rem] rounded-full bg-sky-500/10 blur-3xl"
            aria-hidden="true"
          />

          <div className="relative mx-auto grid max-w-7xl gap-14 px-5 pb-20 pt-16 sm:px-8 sm:pb-24 sm:pt-20 lg:grid-cols-[minmax(0,1.08fr)_minmax(0,0.92fr)] lg:items-center lg:gap-16 lg:pb-28 lg:pt-24">
            <div>
              <p className="inline-flex items-center gap-2 rounded-full border border-signal-400/25 bg-signal-400/10 px-3 py-1 text-xs font-medium tracking-wide text-signal-300">
                <span className="size-1.5 rounded-full bg-signal-300" aria-hidden="true" />
                Enterprise incident intelligence
              </p>

              <h1 className="mt-6 max-w-2xl font-display text-4xl leading-[1.04] tracking-[-0.025em] text-white sm:text-5xl lg:text-[4.05rem]">
                When systems fail, make the next move{' '}
                <span className="text-signal-300">clear.</span>
              </h1>

              <p className="mt-6 max-w-xl text-base leading-7 text-slate-300 sm:text-lg sm:leading-8">
                IntegrAI is an enterprise technical incident intelligence platform in development.
                It is being built to help operations, SRE and engineering teams understand failures,
                identify probable causes and produce structured incident reports — with uncertainty
                made explicit. The incident workspace now captures and tracks technical incidents.
              </p>

              <div className="mt-8 flex flex-col gap-3 sm:flex-row">
                <Link
                  href="/incidents"
                  className="inline-flex items-center justify-center gap-2 rounded-full bg-signal-400 px-5 py-3 text-sm font-semibold text-ink-950 transition-colors hover:bg-signal-300"
                >
                  Open incident workspace
                  <span aria-hidden="true">→</span>
                </Link>
                <a
                  href="#blueprint"
                  className="inline-flex items-center justify-center gap-2 rounded-full border border-white/15 px-5 py-3 text-sm font-medium text-white transition-colors hover:border-white/30 hover:bg-white/5"
                >
                  Explore the blueprint
                  <ArrowDownIcon />
                </a>
              </div>

              <div className="mt-8 flex max-w-xl items-start gap-3 rounded-r-xl border-l-2 border-amber-400/70 bg-amber-400/[0.06] px-4 py-3.5 text-sm leading-6 text-amber-50/90">
                <span
                  className="mt-2 size-1.5 shrink-0 rounded-full bg-amber-300"
                  aria-hidden="true"
                />
                <p>
                  <span className="font-semibold text-amber-100">
                    Triage follows the configured provider.
                  </span>{' '}
                  The default model provider is unavailable. Local development can opt into a
                  deterministic mock provider whose output is always labelled as synthetic demo data
                  — never real model inference. The opt-in temporary Kaggle-hosted Qwen endpoint is
                  live-verified for integration, with no production SLA. Live provider status is
                  shown below.
                </p>
              </div>
            </div>

            <PlatformStatus />
          </div>
        </section>

        <section
          id="blueprint"
          aria-labelledby="blueprint-title"
          className="scroll-mt-24 bg-mist-50 py-20 sm:py-28"
        >
          <div className="mx-auto max-w-7xl px-5 sm:px-8">
            <SectionIntro
              id="blueprint-title"
              eyebrow="Platform blueprint"
              title="From scattered signals to a defensible incident record."
              description="IntegrAI is designed around the work incident teams actually do: gather evidence, reason about cause, choose a safe next step and leave a clear record. Incident capture and tracking are available in the workspace; the wider capabilities below remain planned."
            />

            <div className="mt-12 grid gap-5 md:grid-cols-2">
              {capabilities.map((capability) => (
                <CapabilityCard key={capability.number} {...capability} />
              ))}
            </div>

            <div className="mt-10 flex flex-col gap-4 rounded-2xl border border-ink-950/10 bg-white/70 p-5 sm:flex-row sm:items-center sm:justify-between sm:px-6">
              <p className="font-mono text-[11px] uppercase tracking-[0.2em] text-slate-500">
                Built for teams behind critical systems
              </p>
              <ul className="flex flex-wrap gap-2">
                {audiences.map((audience) => (
                  <li
                    key={audience}
                    className="rounded-full border border-ink-950/10 bg-white px-3 py-1 text-xs font-medium text-slate-700"
                  >
                    {audience}
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </section>

        <section
          id="principles"
          aria-labelledby="principles-title"
          className="relative scroll-mt-24 overflow-hidden bg-ink-900 py-20 text-white sm:py-28"
        >
          <div
            className="principles-grid pointer-events-none absolute inset-0"
            aria-hidden="true"
          />

          <div className="relative mx-auto max-w-7xl px-5 sm:px-8">
            <div className="grid gap-12 lg:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)] lg:gap-16">
              <div>
                <SectionIntro
                  inverted
                  id="principles-title"
                  eyebrow="Design commitments"
                  title="Built for high-trust work from the first line of code."
                  description="IntegrAI is intended for incidents where evidence is sensitive, recommendations can cause harm and every output needs to be defensible. The foundation is shaped around those constraints."
                />

                <div className="mt-8 rounded-2xl border border-white/10 bg-white/[0.04] p-5">
                  <p className="font-mono text-[10px] uppercase tracking-[0.2em] text-amber-300">
                    Model boundary · unavailable by default
                  </p>
                  <p className="mt-2.5 text-sm leading-6 text-slate-300">
                    All model access sits behind one internal provider boundary with typed request
                    and result contracts. The default adapter is unavailable and never fabricates
                    output. An opt-in local-development mock provider returns deterministic output
                    that is always labelled synthetic and never presented as real inference. There
                    is no generic LLM fallback.
                  </p>
                </div>
              </div>

              <ol className="grid gap-px overflow-hidden rounded-2xl border border-white/10 bg-white/10 sm:grid-cols-2">
                {principles.map((principle, index) => (
                  <li key={principle.title} className="bg-ink-900 p-6 sm:p-7">
                    <span className="font-mono text-xs tracking-[0.18em] text-signal-300">
                      {String(index + 1).padStart(2, '0')}
                    </span>
                    <h3 className="mt-4 text-lg font-semibold tracking-[-0.01em] text-white">
                      {principle.title}
                    </h3>
                    <p className="mt-2.5 text-sm leading-6 text-slate-400">
                      {principle.description}
                    </p>
                  </li>
                ))}
              </ol>
            </div>

            <div className="mt-12 flex flex-col gap-5 rounded-2xl border border-white/10 bg-white/[0.03] p-5 sm:p-6 lg:flex-row lg:items-center lg:justify-between">
              <p className="font-mono text-[10px] uppercase tracking-[0.22em] text-slate-500">
                Planned model path · not active in this build
              </p>
              <ol className="flex flex-col gap-2.5 text-sm text-slate-300 sm:flex-row sm:flex-wrap sm:items-center sm:gap-4">
                {plannedModelPath.map((step, index) => (
                  <li key={step} className="flex items-center gap-4">
                    <span>{step}</span>
                    {index < plannedModelPath.length - 1 && (
                      <span className="text-slate-600" aria-hidden="true">
                        →
                      </span>
                    )}
                  </li>
                ))}
              </ol>
            </div>
          </div>
        </section>

        <section
          id="status"
          aria-labelledby="status-title"
          className="scroll-mt-24 bg-mist-50 py-20 sm:py-28"
        >
          <div className="mx-auto max-w-7xl px-5 sm:px-8">
            <SectionIntro
              id="status-title"
              eyebrow="Workspace status"
              title="A real foundation, with the boundaries made visible."
              description="The engineering base, incident workflow and an opt-in live-verified model integration are available. This page reports actual service health and clearly separates what is built from what is planned."
            />

            <div className="mt-12 grid gap-5 lg:grid-cols-3">
              <StatusColumn
                tone="built"
                title="Built and available"
                badge="Built"
                description="The engineering base plus the first incident workflow."
                items={[
                  'Next.js and FastAPI applications with a local Docker Compose stack',
                  'Incident submission, MongoDB storage, listing, detail and re-triage actions',
                  'Nine-field triage display with explicit completed, unavailable and failed states',
                  'Opt-in, live-verified Qwen inference through the fine-tuned Qwen3.5-2B + IntegrAI LoRA adapter on a temporary Kaggle GPU endpoint',
                  'Model status reporting and synthetic demo-output labelling for the opt-in mock provider',
                  'An unavailable-by-default model provider boundary with no generic LLM fallback',
                  'API health checks, JSON logs, request IDs and safe error responses',
                  'Strict typing, automated tests and CI configuration',
                ]}
              />
              <StatusColumn
                tone="planned"
                title="In progress or planned"
                badge="Planned"
                description="Work that is underway or documented as design, but not yet available as a feature."
                items={[
                  'Quantitative model quality evaluation is pending; no accuracy, benchmark or human-review results exist yet',
                  'Permanent GPU inference hosting and a production availability target to replace the temporary Kaggle endpoint',
                  'OIDC authentication and tenant-scoped RBAC architecture',
                  'Log and evidence ingestion and broader incident lifecycle management',
                ]}
              />
              <StatusColumn
                tone="pending"
                title="Not enabled by default"
                badge="Unavailable"
                description="Deliberately off by default."
                items={[
                  'Generated incident reports',
                  'Authentication provider integration and customer tenant management',
                  'Billing and subscriptions',
                ]}
              />
            </div>

            <p className="mt-6 max-w-3xl text-xs leading-5 text-slate-500">
              The status card above calls this deployment&apos;s{' '}
              <code className="font-mono text-slate-600">/health/ready</code> and{' '}
              <code className="font-mono text-slate-600">/api/v1/model/status</code> endpoints from
              your browser. Readiness reports infrastructure health only, and model status reports
              the configured provider and whether its output is synthetic. A live provider status
              confirms endpoint connectivity, not validated accuracy, production availability or
              product readiness. The workspace stores incidents through{' '}
              <code className="font-mono text-slate-600">/api/v1/incidents</code> for the configured
              local workspace tenant.
            </p>
          </div>
        </section>
      </main>

      <footer className="border-t border-white/10 bg-ink-950 text-white">
        <div className="mx-auto flex max-w-7xl flex-col gap-8 px-5 py-10 sm:px-8 md:flex-row md:items-end md:justify-between">
          <div>
            <Brand />
            <p className="mt-4 max-w-md text-sm leading-6 text-slate-400">
              Enterprise technical incident intelligence, being built with evidence discipline from
              the foundations up.
            </p>
          </div>

          <div className="flex flex-col gap-3 md:items-end">
            <nav
              aria-label="Footer"
              className="flex flex-wrap gap-x-5 gap-y-2 text-sm text-slate-400"
            >
              <Link href="/incidents" className="transition-colors hover:text-white">
                Incidents
              </Link>
              <a href="#blueprint" className="transition-colors hover:text-white">
                Blueprint
              </a>
              <a href="#principles" className="transition-colors hover:text-white">
                Principles
              </a>
              <a href="#status" className="transition-colors hover:text-white">
                Status
              </a>
            </nav>
            <p className="font-mono text-[10px] uppercase tracking-[0.18em] text-slate-600">
              Incident workspace · No real AI inference without a verified provider
            </p>
          </div>
        </div>
      </footer>
    </div>
  );
}
