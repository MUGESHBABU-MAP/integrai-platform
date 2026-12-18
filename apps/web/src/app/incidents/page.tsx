import type { Metadata } from 'next';

import { IncidentWorkspace } from '@/components/incident-workspace';
import { SiteFooter } from '@/components/site-footer';
import { SiteHeader } from '@/components/site-header';

export const metadata: Metadata = {
  title: 'Incident workspace — IntegrAI',
  description:
    'Submit and track technical incidents with structured records and an explicit, honest triage state.',
};

export default function IncidentsPage() {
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
            className="pointer-events-none absolute -top-32 right-[-10rem] size-[28rem] rounded-full bg-signal-500/15 blur-3xl"
            aria-hidden="true"
          />
          <div className="relative mx-auto max-w-7xl px-5 pb-14 pt-12 sm:px-8 sm:pb-16 sm:pt-14">
            <p className="inline-flex items-center gap-2 rounded-full border border-signal-400/25 bg-signal-400/10 px-3 py-1 text-xs font-medium tracking-wide text-signal-300">
              <span className="size-1.5 rounded-full bg-signal-300" aria-hidden="true" />
              Incident workspace
            </p>
            <h1 className="mt-5 max-w-3xl font-display text-3xl leading-[1.08] tracking-[-0.02em] text-white sm:text-4xl lg:text-[3.25rem]">
              Record the incident. Keep the evidence honest.
            </h1>
            <p className="mt-5 max-w-2xl text-sm leading-7 text-slate-300 sm:text-base sm:leading-8">
              Submit technical incidents and track them in this local workspace. Every record is
              stored in MongoDB with a server-owned tenant identifier and an explicit triage state.
              Model output appears only when a configured provider is available; synthetic demo
              output is always labelled.
            </p>
          </div>
        </section>

        <section className="mx-auto max-w-7xl px-5 py-10 sm:px-8 sm:py-12">
          <IncidentWorkspace />
        </section>
      </main>

      <SiteFooter />
    </div>
  );
}
