import { useEffect, useId, useRef, useState, type KeyboardEvent } from 'react'
import { useTheme, type ThemePreference } from '../lib/theme'
import { Icon, type IconName } from './ui'

interface Option {
  value: ThemePreference
  label: string
  icon: IconName
}

const OPTIONS: Option[] = [
  { value: 'light', label: 'Claro', icon: 'sun' },
  { value: 'dark', label: 'Oscuro', icon: 'moon' },
  { value: 'system', label: 'Sistema', icon: 'monitor' },
]

/** Where the menu opens, so it never leaves the screen: up from the menu footer, to the side of a collapsed menu, or down. */
export type ThemeMenuPlacement = 'down' | 'up' | 'side'

const PLACEMENT: Record<ThemeMenuPlacement, string> = {
  down: 'top-full right-0 mt-2',
  up: 'bottom-full right-0 mb-2',
  side: 'bottom-0 left-full ml-3',
}

/**
 * Chooses the theme of the interface: light, dark, or the one of the system. A small icon-only
 * button (the icon is the active theme) that opens a menu with the three options, each with its
 * icon and name; the active one is marked with a check, not by color alone.
 *
 * Keyboard: Enter/Space/ArrowDown open it, the arrows move (Home/End too), Enter/Space choose,
 * Esc closes and gives the focus back to the button.
 */
export function ThemeToggle({ placement = 'down' }: { placement?: ThemeMenuPlacement }) {
  const { preference, setPreference } = useTheme()
  const menuId = useId()
  const [open, setOpen] = useState(false)
  const root = useRef<HTMLDivElement>(null)
  const button = useRef<HTMLButtonElement>(null)
  const items = useRef<(HTMLButtonElement | null)[]>([])

  const active = OPTIONS.find((o) => o.value === preference) ?? OPTIONS[2]

  const close = (restoreFocus: boolean) => {
    setOpen(false)
    if (restoreFocus) button.current?.focus()
  }

  // When it opens, the focus goes to the chosen option.
  useEffect(() => {
    if (!open) return
    const index = Math.max(
      0,
      OPTIONS.findIndex((o) => o.value === preference),
    )
    items.current[index]?.focus()
    // Only when it opens: choosing an option closes it.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open])

  // A click outside closes it.
  useEffect(() => {
    if (!open) return
    const onPointerDown = (e: PointerEvent) => {
      if (!root.current?.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('pointerdown', onPointerDown)
    return () => document.removeEventListener('pointerdown', onPointerDown)
  }, [open])

  const onMenuKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    const current = items.current.findIndex((el) => el === document.activeElement)
    const move = (to: number) => {
      e.preventDefault()
      items.current[(to + OPTIONS.length) % OPTIONS.length]?.focus()
    }
    if (e.key === 'ArrowDown') move(current + 1)
    else if (e.key === 'ArrowUp') move(current - 1)
    else if (e.key === 'Home') move(0)
    else if (e.key === 'End') move(OPTIONS.length - 1)
    else if (e.key === 'Escape') {
      e.preventDefault()
      e.stopPropagation()
      close(true)
    } else if (e.key === 'Tab') setOpen(false)
  }

  return (
    <div ref={root} className="relative">
      <button
        ref={button}
        type="button"
        aria-label="Tema"
        title={`Tema: ${active.label}`}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={open ? menuId : undefined}
        onClick={() => setOpen((v) => !v)}
        onKeyDown={(e) => {
          if (e.key === 'ArrowDown' && !open) {
            e.preventDefault()
            setOpen(true)
          }
        }}
        className="press flex size-9 items-center justify-center rounded-control text-ink-soft transition-colors duration-150 ease-out hover:bg-panel-2 hover:text-ink motion-reduce:transition-none"
      >
        <Icon name={active.icon} size={18} />
      </button>

      {open && (
        <div
          id={menuId}
          role="menu"
          aria-label="Tema"
          onKeyDown={onMenuKeyDown}
          className={`absolute z-50 w-40 animate-fade-in rounded-control border border-line bg-panel p-1 shadow-float ${PLACEMENT[placement]}`}
        >
          {OPTIONS.map((option, index) => {
            const chosen = option.value === preference
            return (
              <button
                key={option.value}
                ref={(el) => {
                  items.current[index] = el
                }}
                type="button"
                role="menuitemradio"
                aria-checked={chosen}
                onClick={() => {
                  setPreference(option.value)
                  close(true)
                }}
                className={`flex min-h-11 w-full items-center gap-2 rounded-md px-2 text-left text-sm transition-colors duration-150 ease-out hover:bg-panel-2 focus-visible:bg-panel-2 motion-reduce:transition-none ${
                  chosen ? 'font-semibold text-ink' : 'text-ink-soft'
                }`}
              >
                <Icon name={option.icon} size={18} />
                <span className="flex-1">{option.label}</span>
                {chosen && <Icon name="check" size={16} />}
              </button>
            )
          })}
        </div>
      )}
    </div>
  )
}
