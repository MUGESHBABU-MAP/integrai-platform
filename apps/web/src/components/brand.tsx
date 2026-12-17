type BrandMarkProps = {
  className?: string;
};

export function BrandMark({ className = 'size-8' }: BrandMarkProps) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden="true" focusable="false" fill="none">
      <rect width="32" height="32" rx="9" fill="#45C9A5" />
      <rect x="9" y="10" width="4" height="12" rx="1.2" fill="#071019" />
      <circle cx="21" cy="11.5" r="2.5" fill="#071019" />
      <path
        d="M21 14v3.25A4.25 4.25 0 0 1 16.75 21.5H14.5"
        stroke="#071019"
        strokeWidth="2.2"
        strokeLinecap="round"
      />
    </svg>
  );
}

export function Brand() {
  return (
    <span className="inline-flex items-center gap-2.5">
      <BrandMark className="size-8" />
      <span className="text-[1.05rem] font-semibold tracking-tight text-white">
        Integr<span className="text-signal-400">AI</span>
      </span>
    </span>
  );
}
