import type { IncidentStatus, Severity, TriageState } from '@/lib/incidents';

const BADGE_BASE =
  'inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-semibold uppercase tracking-[0.12em]';

const SEVERITY_STYLES: Record<Severity, string> = {
  LOW: 'border-slate-300 bg-slate-100 text-slate-700',
  MEDIUM: 'border-amber-300 bg-amber-50 text-amber-800',
  HIGH: 'border-orange-300 bg-orange-50 text-orange-800',
  CRITICAL: 'border-rose-300 bg-rose-50 text-rose-800',
  UNKNOWN: 'border-slate-300 bg-white text-slate-600',
};

const STATUS_STYLES: Record<IncidentStatus, string> = {
  open: 'border-signal-600/25 bg-signal-50 text-signal-700',
};

const TRIAGE_STYLES: Record<TriageState['status'], { label: string; className: string }> = {
  completed: {
    label: 'Triage completed',
    className: 'border-signal-600/25 bg-signal-50 text-signal-700',
  },
  unavailable: {
    label: 'Triage unavailable',
    className: 'border-amber-600/25 bg-amber-50 text-amber-800',
  },
  failed: {
    label: 'Triage failed',
    className: 'border-rose-600/25 bg-rose-50 text-rose-800',
  },
};

export function SeverityBadge({ severity }: { severity: Severity }) {
  return <span className={`${BADGE_BASE} ${SEVERITY_STYLES[severity]}`}>{severity}</span>;
}

export function IncidentStatusBadge({ status }: { status: IncidentStatus }) {
  return (
    <span className={`${BADGE_BASE} ${STATUS_STYLES[status]}`}>
      {status === 'open' ? 'Open' : status}
    </span>
  );
}

export function TriageStatusBadge({ status }: { status: TriageState['status'] }) {
  const style = TRIAGE_STYLES[status];
  return <span className={`${BADGE_BASE} ${style.className}`}>{style.label}</span>;
}

export function SyntheticOutputBadge() {
  return (
    <span className={`${BADGE_BASE} border-amber-600/25 bg-amber-50 text-amber-900`}>
      Synthetic demo
    </span>
  );
}
