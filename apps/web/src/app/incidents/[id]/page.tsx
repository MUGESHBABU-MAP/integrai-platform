import type { Metadata } from 'next';

import { IncidentDetail } from '@/components/incident-detail';
import { SiteFooter } from '@/components/site-footer';
import { SiteHeader } from '@/components/site-header';

export const metadata: Metadata = {
  title: 'Incident details — IntegrAI',
  description:
    'Review a stored technical incident and its structured triage state or explicit unavailability.',
};

type IncidentDetailPageProps = {
  params: Promise<{ id: string }>;
};

export default async function IncidentDetailPage({ params }: IncidentDetailPageProps) {
  const { id } = await params;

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
          <div className="relative mx-auto max-w-7xl px-5 pb-12 pt-12 sm:px-8 sm:pb-14 sm:pt-14">
            <p className="font-mono text-[10px] uppercase tracking-[0.22em] text-signal-300">
              Incident workspace
            </p>
            <h1 className="mt-4 max-w-3xl font-display text-3xl leading-[1.08] tracking-[-0.02em] text-white sm:text-4xl">
              Incident record
            </h1>
            <p className="mt-4 max-w-2xl text-sm leading-7 text-slate-300 sm:text-base sm:leading-8">
              Review the submitted technical details and the triage state returned for this
              incident.
            </p>
          </div>
        </section>

        <section className="mx-auto max-w-7xl px-5 py-10 sm:px-8 sm:py-12">
          <IncidentDetail incidentId={id} />
        </section>
      </main>

      <SiteFooter />
    </div>
  );
}
