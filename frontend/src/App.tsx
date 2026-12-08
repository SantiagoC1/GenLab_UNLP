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

// Development only: the page that shows every component of the UI kit (/dev/ui).
// This page is excluded from production builds.
const DevUiPage = import.meta.env.DEV
  ? lazy(() => import('./components/ui/DevUiPage'))
  : null

function ProtectedRoute() {
  const { session } = useRol()
  const location = useLocation()

  if (!session) {
    // Only an expired session carries the notice and the way back.
    // A manual logout does not.
    const state = isSessionExpired()
      ? { expired: true, from: location }
      : undefined

    return <Navigate to="/ingresar" replace state={state} />
  }

  if (session.mustChangePassword) {
    return <Navigate to="/cambiar-contrasena" replace />
  }

  return <Layout />
}

export default function App() {
  const { rol } = useRol()

  const initialRoute = initialScreen(rol)

  const publicScreens = PANTALLAS.filter(
    (screen) => screen.rol === 'publico',
  )

  const authorizedScreens = PANTALLAS.filter(
    (screen) =>
      screen.rol !== 'publico' &&
      screen.rol === rol,
  )

  return (
    <>
      <ConnectionBanner />

      <Routes>
        {publicScreens.map(({ ruta, componente: Screen }) => (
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
                <Screen />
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
          {authorizedScreens.map(
            ({ rol: role, ruta, componente: Screen }) => (
              <Route
                key={`${role}/${ruta}`}
                path={`/${role}/${ruta}`}
                element={<Screen />}
              />
            ),
          )}

          <Route path="/avisos" element={<AvisosPantalla />} />

          <Route
            path="*"
            element={
              <Navigate
                to={
                  initialRoute
                    ? `/${rol}/${initialRoute}`
                    : '/ingresar'
                }
                replace
              />
            }
          />
        </Route>
      </Routes>
    </>
  )
}