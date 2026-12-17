import Link from 'next/link';

import { Brand } from '@/components/brand';

export function SiteFooter() {
  return (
    <footer className="border-t border-white/10 bg-ink-950 text-white">
      <div className="mx-auto flex max-w-7xl flex-col gap-8 px-5 py-10 sm:px-8 md:flex-row md:items-end md:justify-between">
        <div>
          <Brand />
          <p className="mt-4 max-w-md text-sm leading-6 text-slate-400">
            Enterprise technical incident intelligence, built with evidence discipline from the
            foundations up.
          </p>
        </div>

        <div className="flex flex-col gap-3 md:items-end">
          <nav
            aria-label="Footer"
            className="flex flex-wrap gap-x-5 gap-y-2 text-sm text-slate-400"
          >
            <Link href="/" className="transition-colors hover:text-white">
              Home
            </Link>
            <Link href="/#blueprint" className="transition-colors hover:text-white">
              Blueprint
            </Link>
            <Link href="/incidents" className="transition-colors hover:text-white">
              Incidents
            </Link>
            <Link href="/#status" className="transition-colors hover:text-white">
              Status
            </Link>
          </nav>
          <p className="font-mono text-[10px] uppercase tracking-[0.18em] text-slate-600">
            Incident workspace · No AI inference without a verified provider
          </p>
        </div>
      </div>
    </footer>
  );
}
