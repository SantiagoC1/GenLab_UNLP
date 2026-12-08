import { Suspense, lazy } from 'react'
import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { BrandLogo } from './components/BrandLogo'
import { ConnectionBanner } from './components/ConnectionBanner'
import { Layout } from './components/Layout'
import { ThemeToggle } from './components/ThemeToggle'
import { isSessionExpired } from './lib/session'
import { PANTALLAS, initialScreen } from './roles/pantallas'
import { useRol } from './roles/rol-context'
import AvisosPantalla from './roles/comun/AvisosPantalla'

// Development only: the page that shows every component of the UI kit (/dev/ui). In a build
// import.meta.env.DEV is false, so this is removed and the page is never shipped.
const DevUiPage = import.meta.env.DEV ? lazy(() => import('./components/ui/DevUiPage')) : null

function ProtectedRoute() {
  const { session } = useRol()
  const location = useLocation()
  if (!session) {
    // Only an expired session carries the notice and the way back; a manual logout does not.
    const state = isSessionExpired() ? { expired: true, from: location } : undefined
    return <Navigate to="/ingresar" replace state={state} />
  }
  if (session.mustChangePassword) return <Navigate to="/cambiar-contrasena" replace />
  return <Layout />
}

export default function App() {
  const { rol } = useRol()
  const inicio = initialScreen(rol)

  return (
    <>
      <ConnectionBanner />
      <Routes>
        {PANTALLAS.filter((p) => p.rol === 'publico').map(({ ruta, componente: Pantalla }) => (
          <Route
            key={ruta}
            path={`/${ruta}`}
            element={
              <main className="mx-auto max-w-md p-4 sm:p-8">
                <div className="mb-8 flex items-start justify-between gap-4">
                  <BrandLogo
                    variant="horizontal"
                    alt="GenLab, genética y biotecnología"
                    width="200"
                    className="h-auto w-48"
                  />
                  <div className="w-36 shrink-0">
                    <ThemeToggle compact />
                  </div>
                </div>
                <Pantalla />
              </main>
            }
          />
        ))}
        {DevUiPage && (
          <Route
            path="/dev/ui"
            element={
              <Suspense fallback={null}>
                <DevUiPage />
              </Suspense>
            }
          />
        )}
        <Route element={<ProtectedRoute />}>
          {PANTALLAS.filter((p) => p.rol !== 'publico').map(
            ({ rol: r, ruta, componente: Pantalla }) => (
              <Route key={`${r}/${ruta}`} path={`/${r}/${ruta}`} element={<Pantalla />} />
            ),
          )}
          <Route path="/avisos" element={<AvisosPantalla />} />
          <Route
            path="*"
            element={<Navigate to={inicio ? `/${rol}/${inicio}` : '/ingresar'} replace />}
          />
        </Route>
      </Routes>
    </>
  )
}
