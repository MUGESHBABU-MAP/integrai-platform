type CapabilityCardProps = {
  number: string;
  title: string;
  description: string;
  deliverables: readonly string[];
};

export function CapabilityCard({ number, title, description, deliverables }: CapabilityCardProps) {
  return (
    <article className="flex h-full flex-col rounded-2xl border border-ink-950/10 bg-white p-6 shadow-[0_1px_0_rgba(7,16,25,0.04)] transition-colors hover:border-signal-500/40 sm:p-7">
      <div className="flex items-center justify-between gap-4">
        <span className="font-mono text-xs tracking-[0.18em] text-slate-400">{number}</span>
        <span className="rounded-full border border-amber-600/20 bg-amber-50 px-2.5 py-1 text-[10px] font-semibold uppercase tracking-[0.14em] text-amber-800">
          Planned
        </span>
      </div>

      <h3 className="mt-6 text-xl font-semibold tracking-[-0.015em] text-ink-950">{title}</h3>
      <p className="mt-3 text-sm leading-6 text-slate-600">{description}</p>

      <ul className="mt-6 space-y-2.5 border-t border-ink-950/10 pt-5 text-sm text-slate-700">
        {deliverables.map((deliverable) => (
          <li key={deliverable} className="flex gap-3">
            <span
              className="mt-2 size-1.5 shrink-0 rounded-full bg-signal-500"
              aria-hidden="true"
            />
            <span>{deliverable}</span>
          </li>
        ))}
      </ul>
    </article>
  );
}
