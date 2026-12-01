import { useId, type ReactNode } from 'react'
import { useTheme, type ThemePreference } from '../lib/theme'

interface Option {
  value: ThemePreference
  label: string
  icon: ReactNode
}

const ICON = {
  width: 18,
  height: 18,
  viewBox: '0 0 24 24',
  fill: 'none',
  stroke: 'currentColor',
  strokeWidth: 2,
  strokeLinecap: 'round',
  strokeLinejoin: 'round',
  'aria-hidden': true,
  className: 'shrink-0',
} as const

const OPTIONS: Option[] = [
  {
    value: 'light',
    label: 'Claro',
    icon: (
      <svg {...ICON}>
        <circle cx="12" cy="12" r="4" />
        <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
      </svg>
    ),
  },
  {
    value: 'dark',
    label: 'Oscuro',
    icon: (
      <svg {...ICON}>
        <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" />
      </svg>
    ),
  },
  {
    value: 'system',
    label: 'Sistema',
    icon: (
      <svg {...ICON}>
        <rect x="3" y="4" width="18" height="12" rx="2" />
        <path d="M8 20h8M12 16v4" />
      </svg>
    ),
  },
]

/**
 * Chooses the theme of the interface: light, dark, or the one of the system. A group of radio
 * buttons, so the arrow keys move between the options and a screen reader reads which one is
 * chosen. The chosen one is also told by its filled background and its stronger text, not by
 * color alone. `compact` shows only the icons (the names stay as the accessible names).
 */
export function ThemeToggle({ compact = false }: { compact?: boolean }) {
  const { preference, setPreference } = useTheme()
  const name = useId()

  return (
    <fieldset className="min-w-0">
      <legend className={compact ? 'sr-only' : 'mb-1 text-sm font-medium text-ink-soft'}>
        Tema
      </legend>
      <div className="flex rounded-control border border-line bg-panel p-0.5">
        {OPTIONS.map((option) => (
          <label key={option.value} className="min-w-0 flex-1">
            <input
              type="radio"
              name={name}
              value={option.value}
              checked={preference === option.value}
              onChange={() => setPreference(option.value)}
              className="peer sr-only"
            />
            <span
              title={compact ? option.label : undefined}
              className={`press flex min-h-11 cursor-pointer items-center justify-center gap-1.5 rounded-md px-2 text-sm text-ink-soft hover:bg-panel-2 peer-checked:bg-brand-solid peer-checked:font-semibold peer-checked:text-on-brand peer-checked:hover:bg-brand-hover peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-brand`}
            >
              {option.icon}
              <span className={compact ? 'sr-only' : ''}>{option.label}</span>
            </span>
          </label>
        ))}
      </div>
    </fieldset>
  )
}
