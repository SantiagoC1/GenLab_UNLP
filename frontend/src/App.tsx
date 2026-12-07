import { Navigate, Route, Routes } from 'react-router-dom'
import { BrandLogo } from './components/BrandLogo'
import { Layout } from './components/Layout'
import { ThemeToggle } from './components/ThemeToggle'
import { isDevAuth } from './lib/session'
import { PANTALLAS, initialScreen } from './roles/pantallas'
import { useRol } from './roles/rol-context'
import AvisosPantalla from './roles/comun/AvisosPantalla'

function ProtectedRoute() {
  const { session } = useRol()

  if (!session && !isDevAuth()) {
    return <Navigate to="/ingresar" replace />
  }

  if (session?.mustChangePassword) {
    return <Navigate to="/cambiar-contrasena" replace />
  }

  return <Layout />
}

export default function App() {
  const { rol, session } = useRol()

  const activeRole = session?.rol ?? rol
  const initialRoute = initialScreen(activeRole)

  const publicScreens = PANTALLAS.filter(
    (screen) => screen.rol === 'publico',
  )

  const authorizedScreens = PANTALLAS.filter(
    (screen) =>
      screen.rol !== 'publico' &&
      screen.rol === activeRole,
  )

  return (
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
                  ? `/${activeRole}/${initialRoute}`
                  : '/ingresar'
              }
              replace
            />
          }
        />
      </Route>
    </Routes>
  )
}