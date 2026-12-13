# 04. Frontend React (explicado desde cero)

## En 1 minuto

El frontend está hecho con **React 19** (la librería que arma la interfaz con funciones llamadas componentes), **Vite** (el que compila y sirve el código mientras se desarrolla), **TypeScript** (JavaScript con tipos, para detectar errores antes de ejecutar) y **Tailwind v4** (clases CSS chicas como `px-4` que se combinan en el HTML). La app tiene una carpeta por rol en `frontend/src/roles/`, y la lista de todas las pantallas está en un solo archivo, `frontend/src/roles/pantallas.ts`. Con esa lista se arman las rutas y el menú. Los datos se piden al backend con `frontend/src/lib/api.ts`, y las pantallas los consumen con TanStack Query (`useQuery` y `useMutation`).

Las versiones salen de `frontend/package.json`: `react ^19.3.1`, `react-router-dom ^7.18.4`, `@tanstack/react-query ^5.104.5`, `vite ^8.3.4`, `tailwindcss ^4.3.3`, `vitest ^5.0.5`.

## Conceptos, uno por uno

### Componente
**Esto es** una función que devuelve pantalla (JSX, que parece HTML dentro de JavaScript). Empieza con mayúscula y se usa como una etiqueta: `<Button />`.
**En el repo:** `Button` en `frontend/src/components/Button.tsx:20`. `App` en `frontend/src/App.tsx:36`.

### Props
**Esto es** los datos que un componente recibe de quien lo usa, como argumentos de una función. TypeScript los describe con una `interface`.
**En el repo:** `interface Props` de `Button` (`components/Button.tsx:3-8`): `variant`, `loading` y `disabledReason`. Se usa así: `<Button variant="danger" loading={true}>Borrar</Button>`. El valor por defecto de `variant` es `'primary'` (línea 21). `children` es lo que va entre las etiquetas.

### Estado (`useState`)
**Esto es** una variable que, cuando cambia, hace que React vuelva a dibujar el componente. Devuelve el valor y una función para cambiarlo.
**En el repo:** `frontend/src/roles/publico/IngresarPantalla.tsx:18-23`, por ejemplo `const [email, setEmail] = useState('')`. Escribir en el campo llama a `setEmail` y la pantalla se actualiza.

### Efecto (`useEffect`)
**Esto es** código que se ejecuta después de dibujar, para tareas "de afuera" (timers, eventos del navegador). Devuelve una función de limpieza opcional.
**En el repo:** `RolProvider.tsx:13-24` escucha el evento `SESSION_EXPIRED_EVENT` del navegador y lo deja de escuchar al desmontarse (el `return () => removeEventListener...`).

### Hook propio
**Esto es** una función que empieza con `use` y combina otros hooks para reutilizar lógica.
**En el repo:** `useDebouncedValue` (`frontend/src/lib/useDebouncedValue.ts:4-13`). Guarda un valor y recién lo actualiza cuando pasaron 300 ms sin cambios; sirve para no pedir al backend en cada letra del buscador. Otros: `useRol` (`roles/rol-context.ts:18`) y `useConsultaAutomatica` (`lib/useConsultaAutomatica.ts`).

### Contexto (`createContext`)
**Esto es** una forma de compartir un dato con todos los componentes de abajo sin pasarlo por props.
**En el repo:** `RolContext` (`roles/rol-context.ts:16`) guarda la sesión y el rol. `RolProvider` (`roles/RolProvider.tsx:7`) lo provee y `useRol()` lo lee.

### Rutas (`react-router-dom`)
**Esto es** la relación entre una URL y el componente que se muestra.
**En el repo:** `App.tsx:51-99`. Las rutas públicas (`/ingresar`, `/registro`) se arman con las pantallas de rol `publico`; las protegidas cuelgan de `<ProtectedRoute />`. La ruta de cada pantalla es `/${rol}/${ruta}` (`App.tsx:87`).

### Guard (protección de rutas)
**Esto es** un componente que decide si se puede entrar.
**En el repo:** `ProtectedRoute` (`App.tsx:17-34`): sin sesión redirige a `/ingresar` (y si la sesión venció, lo avisa); si hay que cambiar la contraseña, redirige a `/cambiar-contrasena`; si no, muestra el `Layout`. El guard por rol es el filtro de `App.tsx:43-45`: solo se registran las rutas de las pantallas cuyo `rol` coincide con el de la sesión. Una ruta de otro rol cae en el comodín `path="*"` (`App.tsx:92-97`) y redirige a la pantalla inicial. **Esto es una comodidad de la interfaz, no seguridad:** la seguridad real está en el backend con `require_role` (ver `08_seguridad_y_calidad.md`).

### Lista de pantallas por rol
**En el repo:** `PANTALLAS` en `roles/pantallas.ts:72` es un arreglo de objetos `Pantalla` (`rol`, `ruta`, `titulo`, `componente`, `oculta?`, definidos en `pantallas.ts:62-70`), con 51 entradas. El menú lateral (`roles/menu.ts`, `components/Layout.tsx`) sale de acá. Para agregar una pantalla hay que sumar una entrada.

### Cliente HTTP
**Esto es** una función que envuelve `fetch` para no repetir encabezados ni manejo de errores.
**En el repo:** `api<T>()` en `lib/api.ts:60`. Agrega `Authorization: Bearer <token>` desde la sesión, usa la URL de `VITE_API_URL` (`api.ts:5`, por defecto `http://localhost:8000`) y corta pedidos que tardan más de 60 s (`REQUEST_TIMEOUT_MS`, línea 8). `json(body)` (línea 88) arma el cuerpo. Las funciones por módulo (`lib/studies.ts`, `lib/presupuesto.ts`, etc.) usan `api()`.

### Manejo de errores
**En el repo:**
- `ApiError` (`api.ts:17`): lleva `status`, `message`, `code` y `errors` por campo.
- `errorMessage(error)` (`api.ts:131`): único lugar que decide qué texto ve la persona. Un 503 de un módulo externo se traduce a "El módulo de obras sociales no está disponible..." con la tabla `MODULOS_EXTERNOS`; un error sin respuesta del servidor se muestra como "No pudimos conectarnos".
- Sesión vencida: `handleInvalidSession` (`api.ts:35`) cierra la sesión solo ante un 401 con `code === 'invalid_session'`.
- Reintentos: `shouldRetryQuery` (`api.ts:147`) no reintenta 4xx ni 503, y reintenta una vez otros fallos.
- Si no hay red, `lib/connection.ts` consulta `/health` y `components/ConnectionBanner.tsx` muestra un cartel.

### Datos del servidor (`useQuery` y `useMutation`)
**Esto es** TanStack Query: `useQuery` pide datos y los guarda en caché con estado de carga y error; `useMutation` ejecuta una acción (guardar, pagar).
**En el repo:** `useQuery({ queryKey: ['users'], queryFn: listUsers })` en `roles/administrador_general/AltaUsuarioPantalla.tsx:54`. `useMutation` en `IngresarPantalla.tsx:40` (credenciales) y `:50` (código). El cliente se crea en `main.tsx:12`.

### Formularios
**Esto es** inputs "controlados": el valor vive en el estado y cada cambio lo actualiza.
**En el repo:** `IngresarPantalla.tsx`: `submitCredentials` (línea 55) hace `event.preventDefault()` y llama a `credentials.mutate()`. El login tiene dos pasos (credenciales y luego código por mail); el segundo formulario aparece cuando `asksForCode` es `true`. Campos reutilizables: `components/TextField.tsx`, `SelectField.tsx`, `PersonFields.tsx`. Validaciones del lado del cliente en `lib/validation.ts`.

### Sesión
**En el repo:** `lib/session.ts`. La sesión se guarda en `sessionStorage` (línea 14-29): vive solo en la pestaña, y al cerrarla hay que ingresar de nuevo. `readSession`, `saveSession`, `clearSession`.

### Tailwind v4 y tokens
**Esto es** una forma de dar estilo con clases utilitarias. En la v4 los valores se definen en el CSS con `@theme`, sin archivo de configuración de JavaScript.
**En el repo:** `frontend/src/index.css:1` hace `@import 'tailwindcss'` y `index.css:25` define `@theme { --color-brand: #5b34d6; ... }`. Los componentes usan nombres como `bg-brand-solid`, `text-ink`, `border-line` (por ejemplo `Button.tsx:12-17`) y nunca colores sueltos (comentario en `index.css:4`). La paleta sale de `docs/instrucciones_paleta_genlab.md`. Vite integra Tailwind con el plugin de `vite.config.ts:7`.

### Tema claro y oscuro
**En el repo:** `lib/theme.ts`. La preferencia (`light`, `dark` o `system`) se guarda en `localStorage` con la clave `genlab:theme` (línea 14). `index.html` aplica el tema guardado antes del primer dibujo (el script de `index.html:13-27`) para que no parpadee. Con `data-theme="dark"` se activa el bloque `:root[data-theme='dark']` de `index.css:160`, que redefine los mismos tokens. `components/ThemeToggle.tsx` es el selector. `main.tsx:16-17` sincroniza y sigue al sistema operativo.

### Tests con Vitest
**Esto es** el corredor de tests de Vite. Con Testing Library se renderiza un componente y se lo prueba como lo vería una persona (por rol y por texto).
**En el repo:** configuración en `vite.config.ts:9-13` (`environment: 'jsdom'`, `globals: true`, `setupFiles`). `src/test-setup.ts` carga `jest-dom`. Ejemplo: `components/ThemeToggle.test.tsx` abre el menú con `screen.getByRole('button', { name: 'Tema' })` y elige una opción. Helpers: `test-utils.tsx` (`renderApp`, `mockApi`, `startTestSession`). Cantidad real: **824 pruebas**; el 13/12/2026 pasaron 820 en Windows y 4 fallaron porque esperan el formato de fecha del locale (`src/roles/carrier/DailyRoutePage.test.tsx` y `RetiroDeMuestrasPantalla.test.tsx`); en el CI de GitHub pasan.

### Calidad del frontend
`npm run lint` corre ESLint (con `eslint-plugin-react-hooks`) y Prettier; `npm run typecheck` corre `tsc --noEmit`; `npm run build` hace typecheck y compila (`package.json`). El CI corre los cuatro (`.github/workflows/ci.yml`, job `frontend`).

### Modo demostración
`npm run demo` compila y sirve la versión de producción en el puerto 5173 (`package.json`). El modo `dev` muestra bajo cada título la referencia interna del escenario (README). La página `/dev/ui`, que muestra el kit de componentes, solo existe en desarrollo (`App.tsx:15`).

## Cómo explicar una pantalla en el coloquio

1. La pantalla está en `roles/<rol>/<Nombre>Pantalla.tsx` y registrada en `roles/pantallas.ts`.
2. Pide datos con una función de `lib/` y `useQuery`.
3. Muestra tres estados: cargando (`Skeleton`), error (`ErrorState` con `errorMessage`) y vacío (`EmptyState`). Están en `components/`.
4. Las acciones usan `useMutation` y avisan con un toast (`components/ToastProvider.tsx`).

## No verificado

- No abrí la aplicación en un navegador para esta guía: todo sale de leer el código.
- Las 4 pruebas que fallan en Windows dependen del locale: verde en el CI, a corregir.
