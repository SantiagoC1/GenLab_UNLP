import type { ReactNode } from 'react'

interface Props {
  children: ReactNode
  /** What the user can do next (usually a Button or a link). */
  action?: ReactNode
}

/** Says what is empty (children) and, when there is one, what to do next (action). */
export function EmptyState({ children, action }: Props) {
  return (
    <div className="rounded-card border border-dashed border-line bg-panel p-6 text-center text-sm text-muted sm:p-10">
      {children}
      {action && <div className="mt-4 flex justify-center">{action}</div>}
    </div>
  )
}
