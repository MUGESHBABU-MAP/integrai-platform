import Link from 'next/link';

import { Brand } from '@/components/brand';

const navigation = [
  { href: '/#blueprint', label: 'Platform blueprint' },
  { href: '/#principles', label: 'Design principles' },
  { href: '/incidents', label: 'Incidents' },
];

export function SiteHeader() {
  return (
    <header className="sticky top-0 z-50 border-b border-white/10 bg-ink-950/90 backdrop-blur-md">
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-4 px-5 sm:px-8">
        <Link href="/" aria-label="IntegrAI home" className="rounded-md">
          <Brand />
        </Link>

        <nav aria-label="Primary" className="hidden items-center gap-8 lg:flex">
          {navigation.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              className="text-sm text-slate-300 transition-colors hover:text-white"
            >
              {item.label}
            </Link>
          ))}
        </nav>

        <div className="flex items-center gap-2">
          <Link
            href="/incidents"
            className="rounded-full border border-white/15 px-3 py-1.5 text-xs font-medium text-slate-200 transition-colors hover:border-white/30 hover:bg-white/5 hover:text-white lg:hidden"
          >
            Incidents
          </Link>
          <Link
            href="/#platform-status"
            className="inline-flex items-center gap-2 rounded-full border border-amber-300/25 bg-amber-300/10 px-3 py-1.5 text-xs font-medium text-amber-100 transition-colors hover:border-amber-300/40 hover:bg-amber-300/15"
          >
            <span className="size-1.5 rounded-full bg-amber-300" aria-hidden="true" />
            <span className="hidden sm:inline">Model integration pending</span>
            <span className="sm:hidden">Model pending</span>
          </Link>
        </div>
      </div>
    </header>
  );
}
