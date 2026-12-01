/**
 * Loading placeholders with the rough size of the content, so nothing jumps when it arrives.
 * The pulse only changes opacity and is off with "reduce motion". Each group is announced once
 * as "Cargando…" and the bars themselves are hidden from screen readers.
 *
 *   <Skeleton className="h-6 w-40" />
 *   <SkeletonText lines={3} />
 *   <SkeletonRows rows={4} />
 */
export function Skeleton({ className = 'h-4 w-full' }: { className?: string }) {
  return (
    <div
      aria-hidden="true"
      className={`animate-pulse rounded-control bg-panel-2 motion-reduce:animate-none ${className}`}
    />
  )
}

export function SkeletonText({
  lines = 3,
  label = 'Cargando…',
}: {
  lines?: number
  label?: string
}) {
  return (
    <div role="status" className="space-y-2">
      <span className="sr-only">{label}</span>
      {Array.from({ length: lines }, (_, i) => (
        <Skeleton key={i} className={`h-4 ${i === lines - 1 && lines > 1 ? 'w-2/3' : 'w-full'}`} />
      ))}
    </div>
  )
}

export function SkeletonRows({ rows = 4, label = 'Cargando…' }: { rows?: number; label?: string }) {
  return (
    <div role="status" className="space-y-2">
      <span className="sr-only">{label}</span>
      {Array.from({ length: rows }, (_, i) => (
        <Skeleton key={i} className="h-12 w-full" />
      ))}
    </div>
  )
}
