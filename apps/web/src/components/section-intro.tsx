type SectionIntroProps = {
  id: string;
  eyebrow: string;
  title: string;
  description: string;
  inverted?: boolean;
};

export function SectionIntro({
  id,
  eyebrow,
  title,
  description,
  inverted = false,
}: SectionIntroProps) {
  return (
    <div className="max-w-3xl">
      <p
        className={`font-mono text-[11px] font-medium uppercase tracking-[0.22em] ${
          inverted ? 'text-signal-300' : 'text-signal-700'
        }`}
      >
        {eyebrow}
      </p>
      <h2
        id={id}
        className={`mt-4 font-display text-3xl leading-[1.08] tracking-[-0.02em] sm:text-4xl lg:text-[2.8rem] ${
          inverted ? 'text-white' : 'text-ink-950'
        }`}
      >
        {title}
      </h2>
      <p
        className={`mt-5 text-base leading-7 sm:text-lg sm:leading-8 ${
          inverted ? 'text-slate-300' : 'text-slate-600'
        }`}
      >
        {description}
      </p>
    </div>
  );
}
