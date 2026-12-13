import { useEffect, useId, useRef, type ReactNode } from 'react'
import { Button } from '../Button'

/**
 * Asks "are you sure?" before something that can not be undone, on the native <dialog> opened
 * with `showModal()`: the browser traps the focus inside, inerts the page behind and closes it
 * with Escape. The screen owns `open`: Escape and "Cancelar" call `onCancel` and the screen
 * closes it.
 *
 *   <ConfirmDialog
 *     open={asking}
 *     title="¿Pedir el remuestreo del estudio 21?"
 *     confirmLabel="Pedir el remuestreo"
 *     variant="destructive"
 *     loading={mutation.isPending}
 *     onConfirm={() => mutation.mutate()}
 *     onCancel={() => setAsking(false)}
 *   >
 *     El estudio vuelve a Turno sacado y el paciente tiene que sacar un turno nuevo.
 *   </ConfirmDialog>
 *
 * The name of the button says what it does ("Pedir el remuestreo"), never just "Aceptar". A
 * destructive one starts with the focus on "Cancelar" (the others on the button that confirms) and does not close with a click outside,
 * so a stray Enter or click can not confirm it. While `loading` nothing closes it.
 */
export function ConfirmDialog({
  open,
  title,
  children,
  confirmLabel = 'Confirmar',
  cancelLabel = 'Cancelar',
  variant = 'default',
  loading = false,
  confirmDisabled = false,
  onConfirm,
  onCancel,
}: {
  open: boolean
  title: string
  children?: ReactNode
  confirmLabel?: string
  cancelLabel?: string
  variant?: 'default' | 'destructive'
  loading?: boolean
  confirmDisabled?: boolean
  onConfirm: () => void
  onCancel: () => void
}) {
  const ref = useRef<HTMLDialogElement>(null)
  const titleId = useId()
  const descriptionId = useId()
  const destructive = variant === 'destructive'

  useEffect(() => {
    const dialog = ref.current
    if (!dialog) return
    if (open && !dialog.open) {
      // Browsers without showModal still get a visible dialog.
      if (typeof dialog.showModal === 'function') dialog.showModal()
      else dialog.setAttribute('open', '')
      // A destructive action starts on "Cancelar"; the others on the button that confirms.
      dialog.querySelector<HTMLElement>('[data-autofocus]')?.focus()
    }
    if (!open && dialog.open) {
      if (typeof dialog.close === 'function') dialog.close()
      else dialog.removeAttribute('open')
    }
  }, [open])

  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      aria-describedby={children ? descriptionId : undefined}
      onCancel={(event) => {
        // Escape. The screen decides: it closes the dialog by setting open to false.
        event.preventDefault()
        if (!loading) onCancel()
      }}
      onClick={(event) => {
        if (!destructive && !loading && event.target === ref.current) onCancel()
      }}
      className="w-full max-w-md rounded-sheet border border-hair bg-panel p-0 text-ink shadow-float"
    >
      <div className="space-y-4 p-5 sm:p-6">
        <h2 id={titleId} className="text-subtitle font-semibold text-ink">
          {title}
        </h2>
        {children && (
          <div id={descriptionId} className="text-sm text-ink-soft">
            {children}
          </div>
        )}
        <div className="flex flex-wrap justify-end gap-2 pt-2">
          <Button
            variant="secondary"
            onClick={onCancel}
            disabled={loading}
            data-autofocus={destructive ? '' : undefined}
          >
            {cancelLabel}
          </Button>
          <Button
            variant={destructive ? 'danger' : 'primary'}
            onClick={onConfirm}
            loading={loading}
            disabled={confirmDisabled}
            data-autofocus={destructive ? undefined : ''}
          >
            {confirmLabel}
          </Button>
        </div>
      </div>
    </dialog>
  )
}
