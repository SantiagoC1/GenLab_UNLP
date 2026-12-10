import { Skeleton as UiSkeleton, SkeletonRows } from './ui'

/** The same loading placeholders as `ui/`, under the names the screens already use. */
export function Skeleton({ className = '' }: { className?: string }) {
  return <UiSkeleton className={className || 'h-4 w-full'} />
}

/** Placeholder with the rough size of the content, so nothing jumps when data arrives. */
export function LoadingBlock({ label = 'Cargando…' }: { label?: string }) {
  return (
    <div role="status" className="space-y-3">
      <span className="sr-only">{label}</span>
      <UiSkeleton className="h-6 w-2/3" />
      <UiSkeleton className="h-24 w-full" />
    </div>
  )
}

/** Skeleton rows for a table or list. */
export function LoadingRows({ rows = 4, label = 'Cargando…' }: { rows?: number; label?: string }) {
  return <SkeletonRows rows={rows} label={label} />
}
