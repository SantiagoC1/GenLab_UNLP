import { useEffect, useMemo, useRef, useState } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { readSidebarCollapsed, saveSidebarCollapsed } from '../lib/sidebar'
import { getPendingNotifications } from '../lib/notifications'
import { menuGroups, menuIcon } from '../roles/menu'
import { PANTALLAS } from '../roles/pantallas'
import { useRol } from '../roles/rol-context'
import { ETIQUETA_ROL } from '../roles/roles'
import { BrandLogo } from './BrandLogo'
import { ChatbotPopup } from './ChatbotPopup'
import { Footer } from './Footer'
import { ThemeToggle } from './ThemeToggle'
import { Icon, type IconName } from './ui'

/** The menu only collapses from 1024px (`lg:`); below it is a drawer and always shows the text. */
const linkClass =
  (collapsed: boolean) =>
  ({ isActive }: { isActive: boolean }) =>
    [
      'group relative flex min-h-11 items-center gap-3 rounded-control px-3 py-2 text-body leading-snug',
      'transition-colors duration-150 ease-out motion-reduce:transition-none',
      collapsed ? 'lg:justify-center lg:gap-0 lg:px-0' : '',
      isActive
        ? 'bg-brand-soft font-semibold text-brand-strong before:absolute before:inset-y-2 before:left-0 before:w-[3px] before:rounded-full before:bg-brand'
        : 'text-ink-soft hover:bg-panel-2 hover:text-ink',
    ].join(' ')

/**
 * What a collapsed menu shows on hover and on keyboard focus, since the text is not visible.
 * It is `position: fixed` and placed from the rect of its item, so the scrolling list of links
 * cannot clip it. Hover counts only with a real pointer; a scroll hides it (the item moved).
 */
function Tip({ children }: { children: string }) {
  const tip = useRef<HTMLSpanElement>(null)
  const [at, setAt] = useState<{ top: number; left: number } | null>(null)

  useEffect(() => {
    const host = tip.current?.parentElement
    if (!host) return
    const show = () => {
      const rect = host.getBoundingClientRect()
      setAt({ top: rect.top + rect.height / 2, left: rect.right + 12 })
    }
    const hide = () => setAt(null)
    const onEnter = () => {
      if (window.matchMedia?.('(hover: hover) and (pointer: fine)').matches) show()
    }
    const onFocus = () => {
      if (host.matches(':focus-visible')) show()
    }
    host.addEventListener('mouseenter', onEnter)
    host.addEventListener('mouseleave', hide)
    host.addEventListener('focusin', onFocus)
    host.addEventListener('focusout', hide)
    window.addEventListener('scroll', hide, true)
    return () => {
      host.removeEventListener('mouseenter', onEnter)
      host.removeEventListener('mouseleave', hide)
      host.removeEventListener('focusin', onFocus)
      host.removeEventListener('focusout', hide)
      window.removeEventListener('scroll', hide, true)
    }
  }, [])

  return (
    <span
      ref={tip}
      aria-hidden="true"
      style={at ? { top: at.top, left: at.left } : undefined}
      className={`pointer-events-none fixed z-50 hidden -translate-y-1/2 rounded-control bg-ink px-2.5 py-1.5 text-caption font-medium whitespace-nowrap text-panel shadow-float transition-opacity duration-150 ease-out motion-reduce:transition-none lg:block ${
        at ? 'opacity-100' : 'opacity-0'
      }`}
    >
      {children}
    </span>
  )
}

function MenuLabel({ collapsed, children }: { collapsed: boolean; children: string }) {
  return <span className={`min-w-0 flex-1 ${collapsed ? 'lg:sr-only' : ''}`}>{children}</span>
}

function MenuIcon({ name }: { name: IconName }) {
  return <Icon name={name} size={18} className="shrink-0" />
}

function NoticeMenuLink({ collapsed }: { collapsed: boolean }) {
  const { rol, session } = useRol()
  const location = useLocation()

  const [pending, setPending] = useState<{
    key: string
    count: number
  } | null>(null)

  const key = JSON.stringify([rol, session?.token ?? null, location.pathname])

  const pendingCount = pending?.key === key ? pending.count : null

  useEffect(() => {
    let active = true
    let requesting = false

    async function refresh() {
      if (requesting) return

      requesting = true

      try {
        const data = await getPendingNotifications()

        if (active) {
          setPending({
            key,
            count: data.count,
          })
        }
      } catch {
        if (active) {
          setPending(null)
        }
      } finally {
        requesting = false
      }
    }

    void refresh()

    const interval = window.setInterval(() => void refresh(), 15000)

    return () => {
      active = false
      window.clearInterval(interval)
    }
  }, [key])

  return (
    <NavLink to="/avisos" className={linkClass(collapsed)}>
      <MenuIcon name="bell" />
      <MenuLabel collapsed={collapsed}>Avisos</MenuLabel>

      {pendingCount !== null && pendingCount > 0 && (
        <span
          aria-label={`${pendingCount} avisos pendientes`}
          className={`rounded-full bg-warn-soft px-2 py-0.5 text-micro font-semibold text-warn tabular ${
            collapsed ? 'lg:absolute lg:top-0.5 lg:right-1 lg:px-1.5' : ''
          }`}
        >
          {pendingCount}
        </span>
      )}
      {collapsed && <Tip>Avisos</Tip>}
    </NavLink>
  )
}

export function Layout() {
  const { rol, session, endSession } = useRol()
  const navigate = useNavigate()
  const location = useLocation()
  const [open, setOpen] = useState(false)
  const menuButton = useRef<HTMLButtonElement>(null)
  const panel = useRef<HTMLElement>(null)
  const groups = useMemo(() => menuGroups(rol, PANTALLAS), [rol])

  // The choice to collapse the menu belongs to the person, so it is kept under their e-mail.
  const userKey = session?.email ?? `rol:${rol}`
  const stored = useMemo(() => readSidebarCollapsed(userKey), [userKey])
  const [choice, setChoice] = useState<{ key: string; collapsed: boolean } | null>(null)
  const collapsed = choice?.key === userKey ? choice.collapsed : stored

  const toggleCollapsed = () => {
    saveSidebarCollapsed(userKey, !collapsed)
    setChoice({ key: userKey, collapsed: !collapsed })
  }

  const close = (restoreFocus: boolean) => {
    setOpen(false)
    if (restoreFocus) menuButton.current?.focus()
  }

  // Esc closes the panel; focus moves into it when it opens (below 1024px it is a drawer).
  useEffect(() => {
    if (!open) return
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') close(true)
    }
    window.addEventListener('keydown', onKeyDown)
    panel.current?.querySelector<HTMLElement>('a, button')?.focus()
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [open])

  // Lock page scroll behind the open drawer.
  useEffect(() => {
    document.body.style.overflow = open ? 'hidden' : ''
    return () => {
      document.body.style.overflow = ''
    }
  }, [open])

  // Where the person is, for the header of the screen on desktop.
  const current = groups
    .flatMap((group) => group.items.map((item) => ({ group: group.title, item })))
    .find(({ item }) => location.pathname === `/${item.rol}/${item.ruta}`)
  const section = location.pathname === '/avisos' ? 'Avisos' : (current?.group ?? null)

  const identity = session?.email ?? ETIQUETA_ROL[rol]
  const initial = identity.trim().charAt(0).toUpperCase()

  return (
    <div className="min-h-dvh lg:flex">
      <header className="sticky top-0 z-30 flex items-center justify-between gap-3 border-b border-hair bg-panel px-4 py-2 pt-[max(0.5rem,env(safe-area-inset-top))] lg:hidden">
        <div className="flex items-center gap-2">
          <BrandLogo variant="icon" alt="" width="28" height="28" />
          <div>
            <p className="text-lg leading-tight font-semibold text-ink">GenLab</p>
            <p className="text-xs text-muted">{ETIQUETA_ROL[rol]}</p>
          </div>
        </div>
        <button
          ref={menuButton}
          type="button"
          aria-label="Abrir menú"
          aria-expanded={open}
          aria-controls="main-navigation"
          onClick={() => setOpen((v) => !v)}
          className="press flex min-h-11 min-w-11 items-center justify-center gap-2 rounded-control border border-line px-3 text-sm font-medium text-ink hover:bg-panel-2"
        >
          <Icon name="menu" size={18} />
          Menú
        </button>
      </header>

      {open && (
        <div
          aria-hidden="true"
          onClick={() => close(true)}
          className="fixed inset-0 z-40 animate-fade-in bg-scrim lg:hidden"
        />
      )}

      <aside
        id="main-navigation"
        ref={panel}
        data-collapsed={collapsed}
        className={`${open ? 'animate-slide-in' : 'invisible'} fixed inset-y-0 left-0 z-50 flex w-72 max-w-[85vw] flex-col border-r border-hair bg-panel px-4 pt-4 pb-[max(1rem,env(safe-area-inset-bottom))] lg:visible lg:sticky lg:top-0 lg:z-auto lg:h-dvh lg:max-w-none lg:shrink-0 lg:animate-none ${
          collapsed
            ? 'lg:w-[var(--layout-sidebar-collapsed)] lg:px-3 lg:pt-3 lg:pb-3'
            : 'lg:w-[var(--layout-sidebar)]'
        }`}
      >
        <div
          className={`mb-4 flex shrink-0 items-center justify-between gap-2 ${collapsed ? 'lg:justify-center' : ''}`}
        >
          <p className="flex items-center gap-2 text-lg font-semibold text-ink">
            <BrandLogo variant="icon" alt="" width="28" height="28" />
            <span className={collapsed ? 'lg:sr-only' : ''}>GenLab</span>
          </p>
          <button
            type="button"
            aria-label="Cerrar menú"
            onClick={() => close(true)}
            className="press min-h-11 min-w-11 rounded-control text-xl leading-none text-muted hover:bg-panel-2 lg:hidden"
          >
            ×
          </button>
        </div>

        <nav
          aria-label="Principal"
          className="-mx-1 min-h-0 flex-1 space-y-4 overflow-y-auto px-1"
          onClick={() => close(false)}
        >
          {groups.map((group, index) => (
            <div
              key={group.title ?? 'menu'}
              role={group.title ? 'group' : undefined}
              aria-label={group.title ?? undefined}
              className="space-y-0.5"
            >
              {group.title && (
                <p
                  aria-hidden="true"
                  className={`px-3 pb-1 text-micro font-semibold tracking-wider text-muted uppercase ${
                    collapsed ? 'lg:hidden' : ''
                  }`}
                >
                  {group.title}
                </p>
              )}
              {group.title && collapsed && index > 0 && (
                <hr aria-hidden="true" className="mx-3 mb-2 hidden border-hair lg:block" />
              )}
              {group.items.map((p) => (
                <NavLink key={p.ruta} to={`/${p.rol}/${p.ruta}`} className={linkClass(collapsed)}>
                  <MenuIcon name={menuIcon(p)} />
                  <MenuLabel collapsed={collapsed}>{p.titulo}</MenuLabel>
                  {collapsed && <Tip>{p.titulo}</Tip>}
                </NavLink>
              ))}
            </div>
          ))}

          <div className="space-y-0.5 border-t border-hair pt-3">
            <NoticeMenuLink collapsed={collapsed} />
          </div>
        </nav>

        <div className="shrink-0 space-y-3 border-t border-hair pt-3">
          {collapsed && (
            <div className="hidden justify-center lg:flex">
              <ThemeToggle placement="side" />
            </div>
          )}

          <div
            className={`group relative flex items-center gap-3 rounded-control bg-panel-2 p-2 ${
              collapsed ? 'lg:justify-center lg:gap-0' : ''
            }`}
          >
            <span
              aria-hidden="true"
              className="flex size-9 shrink-0 items-center justify-center rounded-full bg-brand-soft text-body font-semibold text-brand-strong"
            >
              {initial}
            </span>
            <span className={`min-w-0 flex-1 ${collapsed ? 'lg:sr-only' : ''}`}>
              <span
                title={session?.email}
                className="block truncate text-caption font-medium text-ink"
              >
                {identity}
              </span>
              {session?.email && (
                <span
                  title={ETIQUETA_ROL[rol]}
                  className="line-clamp-2 text-micro leading-snug text-muted"
                >
                  {ETIQUETA_ROL[rol]}
                </span>
              )}
            </span>
            {/* Below 1024px the menu is a drawer and never collapsed, so the button always goes here */}
            <div className={collapsed ? 'lg:hidden' : ''}>
              <ThemeToggle placement="up" />
            </div>
            {collapsed && <Tip>{`${identity} · ${ETIQUETA_ROL[rol]}`}</Tip>}
          </div>

          <button
            type="button"
            onClick={() => {
              endSession()
              navigate('/ingresar')
            }}
            className={`press group relative flex min-h-11 w-full items-center gap-3 rounded-control border border-line px-3 py-2 text-left text-body text-ink-soft hover:bg-panel-2 ${
              collapsed ? 'lg:justify-center lg:gap-0 lg:px-0' : ''
            }`}
          >
            <Icon name="logOut" size={18} className="shrink-0" />
            <span className={collapsed ? 'lg:sr-only' : ''}>Cerrar sesión</span>
            {collapsed && <Tip>Cerrar sesión</Tip>}
          </button>
        </div>
      </aside>

      <div className="min-w-0 flex-1">
        <div className="sticky top-0 z-20 hidden h-[var(--layout-topbar)] items-center gap-3 border-b border-hair bg-bg px-10 lg:flex">
          <button
            type="button"
            aria-label={collapsed ? 'Expandir menú lateral' : 'Contraer menú lateral'}
            aria-expanded={!collapsed}
            aria-controls="main-navigation"
            onClick={toggleCollapsed}
            className="press flex size-9 items-center justify-center rounded-control text-ink-soft transition-colors duration-150 ease-out hover:bg-panel-2 hover:text-ink motion-reduce:transition-none"
          >
            <Icon name="panelLeft" size={18} />
          </button>
          {section && (
            <p className="text-caption font-medium text-ink-soft">
              <span className="text-muted">{ETIQUETA_ROL[rol]}</span>
              <span aria-hidden="true" className="px-2 text-muted">
                /
              </span>
              {section}
            </p>
          )}
        </div>

        <main key={location.pathname} className="px-4 py-6 sm:px-6 lg:px-10 lg:py-8">
          <Outlet />
          <Footer />
          {/* Room so the floating chatbot button never covers the last action of a screen */}
          {rol === 'paciente' && <div aria-hidden="true" className="h-20" />}
        </main>
      </div>

      {rol === 'paciente' && <ChatbotPopup />}
    </div>
  )
}
