import type { ReactNode } from 'react'
import { EmptyState as UiEmptyState } from './ui'

interface Props {
  children: ReactNode
  /** What the user can do next (usually a Button or a link). */
  action?: ReactNode
  /** The reason or the way out, under the message. */
  description?: ReactNode
}

/**
 * Says what is empty (children) and, when there is one, what to do next (action). It is the
 * `EmptyState` of `ui/` with the message as children, for the screens that already use this one.
 */
export function EmptyState({ children, action, description }: Props) {
  return <UiEmptyState compact title={children} description={description} action={action} />
}
