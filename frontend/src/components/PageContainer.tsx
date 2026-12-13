import type { ReactNode } from 'react'

/**
 * The content column of every screen: one reading width (`max-w-6xl`), centered, with the same
 * vertical rhythm between the header and the sections (`space-y-6`; a block that sets its own
 * margin keeps it). The padding around it comes from the layout and grows with the screen.
 * Direct children take the whole width of the column, so blocks line up.
 * `wide` is kept for the screens that already pass it; the width is the same for all.
 */
export function PageContainer({ children }: { children: ReactNode; wide?: boolean }) {
  return (
    <section className="mx-auto w-full max-w-6xl animate-fade-in space-y-6 [&>*]:min-w-0">
      {children}
    </section>
  )
}
