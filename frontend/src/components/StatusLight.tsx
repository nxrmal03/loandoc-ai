import { useHealth, type Health } from '../hooks/useHealth'

const LOOK: Record<Health, { label: string; dot: string }> = {
  checking: { label: 'Checking', dot: 'bg-warm-400 animate-pulse' },
  connected: { label: 'Connected', dot: 'bg-emerald-400 shadow-[0_0_6px_rgba(52,211,153,0.6)]' },
  degraded: { label: 'Degraded', dot: 'bg-amber-400' },
  offline: { label: 'Offline', dot: 'bg-red-500' },
}

export function StatusLight() {
  const { label, dot } = LOOK[useHealth()]
  return (
    <div role="status" title={`Server: ${label}`} className="flex flex-shrink-0 items-center gap-1.5">
      <span aria-hidden="true" className={`h-2 w-2 rounded-full ${dot}`} />
      <span className="sr-only sm:not-sr-only text-xs font-medium text-warm-500">{label}</span>
    </div>
  )
}
