import { useHealth, type Health } from '../hooks/useHealth'

const LOOK: Record<Health, { label: string; dot: string; text: string }> = {
  checking: { label: 'Checking', dot: 'bg-line-strong animate-pulse', text: 'text-muted' },
  connected: { label: 'Connected', dot: 'bg-ok', text: 'sr-only text-muted sm:not-sr-only' },
  degraded: { label: 'Limited', dot: 'border-2 border-line-strong bg-white', text: 'text-ink' },
  offline: { label: 'Offline', dot: 'bg-danger', text: 'text-danger' },
}

export function StatusLight() {
  const { label, dot, text } = LOOK[useHealth()]
  return (
    <div role="status" title={`Server: ${label}`} className="flex flex-shrink-0 items-center gap-1.5">
      <span aria-hidden="true" className={`h-2 w-2 rounded-full ${dot}`} />
      {/* On a phone only the usual state is left to the dot; problems are always spelled out. */}
      <span className={`text-[0.8125rem] ${text}`}>{label}</span>
    </div>
  )
}
