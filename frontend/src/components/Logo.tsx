interface Props {
  size?: number
  /** Show the product name beside the mark. */
  withName?: boolean
}

/** A folded page with one highlighted line. Same drawing as public/logo.svg. */
export function Logo({ size = 28, withName = false }: Props) {
  return (
    <span className="inline-flex items-center gap-2.5">
      <svg width={size} height={size} viewBox="0 0 32 32" fill="none" aria-hidden="true">
        <path d="M5 5a3 3 0 0 1 3-3h12l7 7v18a3 3 0 0 1-3 3H8a3 3 0 0 1-3-3V5Z" fill="#1E3A8A" />
        <path d="M20 2l7 7h-5a2 2 0 0 1-2-2V2Z" fill="#8FA3DC" />
        <path d="M10 13h8M10 24h9" stroke="#fff" strokeWidth="2" strokeLinecap="round" />
        <rect x="8" y="16" width="16" height="5" rx="1" fill="#FBE08D" />
      </svg>
      {withName && <span className="text-lg font-semibold tracking-tight text-ink">LoanDoc AI</span>}
    </span>
  )
}
