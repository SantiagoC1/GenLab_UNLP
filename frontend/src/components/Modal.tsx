import { useEffect, useId, useRef, type ReactNode } from 'react'

interface Props {
  open: boolean
  title: string
  onClose: () => void
  children: ReactNode
  /** Buttons for the bottom of the dialog. */
  actions?: ReactNode
  /** false while an action is running: Esc and a click outside do not close it. */
  dismissible?: boolean
}

/**
 * Modal on the native <dialog>: focus trap, Esc, inert background and the top layer come from
 * the browser. Opened with showModal(), so it is a real modal and not just a styled box.
 */
export function Modal({ open, title, onClose, children, actions, dismissible = true }: Props) {
  const ref = useRef<HTMLDialogElement>(null)
  const titleId = useId()

  useEffect(() => {
    const dialog = ref.current
    if (!dialog) return
    if (open && !dialog.open) dialog.showModal()
    if (!open && dialog.open) dialog.close()
  }, [open])

  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      onClose={onClose}
      onCancel={(e) => {
        if (!dismissible) e.preventDefault()
      }}
      onClick={(e) => {
        // A click on the backdrop lands on the dialog element itself
        if (dismissible && e.target === ref.current) ref.current?.close()
      }}
      className="w-full max-w-md rounded-sheet border border-hair bg-panel p-0 shadow-float"
    >
      <div className="space-y-4 p-5 sm:p-6">
        <h2 id={titleId} className="text-subtitle font-semibold text-ink">
          {title}
        </h2>
        <div className="text-sm text-ink-soft">{children}</div>
        {actions && <div className="flex flex-wrap justify-end gap-2 pt-2">{actions}</div>}
      </div>
    </dialog>
  )
}
