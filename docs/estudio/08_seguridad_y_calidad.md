# 08. Seguridad y calidad

## En 1 minuto

La autenticación es con contraseña y, desde un dispositivo nuevo, un código que llega por mail (Supabase Auth). Después del login el backend entrega un token firmado (HS256) que dura `SESSION_EXPIRE_MINUTES` (30). Cada endpoint declara qué roles lo pueden usar con `require_role`; el frontend también oculta rutas por rol, pero eso es solo comodidad: **la barrera real es el backend**. La cuenta se bloquea a los 5 intentos fallidos. Hay auditoría de cambios en `audit_log`. La calidad se controla con ruff, pytest, ESLint, Prettier, tsc y Vitest en el CI. No hay tests de punta a punta ni pruebas contra los módulos reales de otros grupos.

## Autenticación

- **Login** (`backend/app/modules/acceso/service.py:195`): valida contra Supabase Auth; si el dispositivo no es de confianza envía un código (`sign_in_with_otp`) y devuelve un `challenge` firmado. `verify_login_code` (`:235`) cierra el ciclo. Detalle en `05_base_de_datos.md`.
- **Tablero de BI:** el login acepta `allowed_roles` (`acceso/schemas.py:31`, `acceso/service.py:224-225`): si el rol no figura, responde 403 después de la contraseña y **antes** de mandar el código por mail. No es la barrera: cada endpoint de `/tablero-bi` exige gerente médico o administrador general (`tablero_bi/router.py:24-28`), y el schema `dw` solo lo lee la service role (`warehouse.sql:304-311`). La plataforma React no manda `allowed_roles`, así que su login no cambia.
- **Token de sesión:** `create_session_token` en `backend/app/core/security.py`; se decodifica con `decode_token` y exige los claims `exp`, `sub` y `typ` (`security.py:53`). Un token de otro tipo (por ejemplo el `challenge`) no abre sesión.
- **Clave de firma:** `SECRET_KEY` de al menos 32 caracteres; si no, el backend lanza `RuntimeError` al firmar (`security.py:23`).
- **Contraseña:** mínimo 8 caracteres (`acceso/validate.py:6`). El código dice que la especificación no define política de contraseñas.
- **Contraseña inicial:** si `must_change_password` es verdadero, `get_current_user` rechaza todo salvo el cambio de contraseña (`security.py:107`).
- **Sesión en el navegador:** `sessionStorage` (`frontend/src/lib/session.ts:14`). Un 401 con `code="invalid_session"` cierra la sesión (`frontend/src/lib/api.ts:35`).
- **Cuentas de autoalta:** quedan sin aprobar hasta que el administrador general las aprueba (`users.approved`, `acceso/router.py`).

## Bloqueo a 5 intentos

`MAX_FAILED_ATTEMPTS` vale 5 (`core/config.py`, `max_failed_attempts`). Cada falla suma en `users.failed_attempts`; al llegar al máximo la cuenta queda `blocked` y responde 423 (`acceso/service.py:174-186`, `AccountBlocked` en `core/errors.py`). Un ingreso correcto reinicia el contador (`service.py:215` y `:258`). El desbloqueo es del administrador general (`POST /users/{user_id}/unblock`, `acceso/router.py`), o a mano con el SQL de la cabecera de `supabase/schema.sql`.

## Permisos por rol

- **Backend (la barrera real):** `require_role(...)` devuelve 403 si el rol no está permitido (`core/security.py:118`). Ejemplos: auditoría solo para el administrador general (`auditoria/router.py:12`); presupuesto para el administrativo (`presupuesto_pago/router.py:56`); estudios del paciente solo para el paciente (`router.py:63`).
- **Propiedad de los datos:** un paciente solo accede a sus estudios. Con el id de un estudio ajeno, el endpoint responde 404, igual que uno inexistente, y no cambia nada (`backend/tests/test_propiedad_de_estudios.py:1-2`; implementación en `presupuesto_pago/paciente.py`, `estudio_del_paciente`).
- **Historia clínica:** tabla `clinical_record_access` (médicos autorizados por el paciente, `schema.sql:173`) y endpoints en `historia_clinica/router.py`; quién autorizó y cuándo queda en `audit_log`.
- **Frontend (solo comodidad):** el filtro `screen.rol === rol` de `frontend/src/App.tsx:43-45` y el guard `ProtectedRoute` (`App.tsx:17-34`). Un usuario que fuerce una URL ajena cae en la redirección, pero aunque llegara a una pantalla, la API le respondería 403.
- **`DEV_AUTH`:** el bypass de desarrollo existe en el backend (`core/dev_auth.py`) y debe estar en `false` en cualquier entorno real. Avisa por log cuando está activo (`warn_if_enabled`). El frontend no lo usa.

## Datos y secretos

- RLS activada en todas las tablas, sin políticas, y permisos quitados a `anon` y `authenticated` (`supabase/schema.sql:578-617`). La service role vive solo en el backend.
- Los tokens de Mercado Pago, las claves de otros grupos y los tokens de las URL de obras sociales no se escriben en logs ni en errores (encabezados de `integrations/mercadopago.py`, `cupones.py` y `obras_sociales.py`, que tiene un filtro `_OcultarTokens`).
- Las claves del chatbot son secretos del servidor y no llegan al frontend (`core/config.py`, comentario).
- El CSV que se genera para el Ministerio neutraliza celdas que empiezan con `=`, `+`, `-` o `@` (`logistics/ministry.py:9-22`, `_sanitize_csv_value`).
- **Hallazgo de seguridad:** el historial de git contiene credenciales de FedEx que estuvieron en `.env.example`. Se agregaron en el commit `c91c2bf` (08/12/2026, en `develop`) y se vaciaron en `fbfd800` (09/12/2026, incluido en el PR #145). Siguen en el historial. Recomendación: rotarlas con quien administra esa cuenta de FedEx antes de hacer público el repo. No se copia el valor en estos documentos.

## Auditoría

`audit_log` registra entidad, acción, usuario, fecha y un resumen (`schema.sql:334`). La escriben los servicios con `record_audit` o `record_audit_safely` (`auditoria/service.py`). `study_state_history` registra cada cambio de estado. La consulta es del administrador general (`auditoria/router.py`). Decisión 10 de la especificación: si el gerente médico también debe consultarla queda pendiente (`Especificacion_requerimientos_GenLab.md`, tabla de decisiones).

## Tests y CI

| Qué | Cómo | Dónde |
|---|---|---|
| Backend | `ruff check`, `ruff format --check`, `pytest` | job `backend` de `.github/workflows/ci.yml` |
| Chatbot (heredado) | lo mismo | job `chatbot` |
| Frontend | `npm run lint` (ESLint y Prettier), `npm run typecheck`, `npm test` (Vitest), `npm run build` | job `frontend` |
| Cuándo | en cada pull request y en cada push a `main` y `develop` | `ci.yml:3-6` |

Cifras reales de la corrida del 13/12/2026: backend **2348 de 2348** pasan, chatbot **135 de 135**, frontend **820 de 824** (las 4 que fallan dependen del formato de fecha del locale de Windows y pasan en el CI). `ruff`, `tsc`, ESLint, Prettier y el build sin observaciones. El tablero de BI (`tablero-vue/`) tiene 19 pruebas, `vue-tsc` y Prettier sin errores, pero **no corre en el CI**.

Qué prueban los tests del backend: reglas de negocio con repositorios en memoria, repositorios de Supabase con un cliente falso (`tests/fake_supabase.py`), clientes reales con HTTP simulado, permisos por rol y propiedad, y coherencia con el esquema (`test_schema.py`, `test_enums.py`). Ninguno usa credenciales reales (`tests/conftest.py:1-28`).

## Qué NO está cubierto (decirlo antes de que pregunten)

- **Sin pruebas end to end** de navegador (no hay Playwright ni Cypress en `frontend/package.json` ni en el CI).
- **Los módulos reales de otros grupos no se probaron en vivo.** Solo hay pruebas con HTTP simulado.
- **El SQL no se ejecuta en el CI.** `test_schema.py` verifica constantes, pero ninguna prueba corre `schema.sql` contra un Postgres. Ver `docs/Operacion_y_despliegue.md` (etapa 2) para probarlo en una base descartable.
- **Sin pruebas de carga** ni de concurrencia real (las RPC usan locks, pero no hay un test que lance pedidos paralelos contra Postgres).
- **Sin límite de pedidos general** (rate limiting) en el backend: solo el bloqueo por intentos de login y el 429 al pedir códigos muy seguido (`acceso/service.py:225`).
- **Política de contraseña mínima:** solo 8 caracteres de largo (`validate.py:6`).
- **ARCA y el Ministerio son simulados**, no hay integración real.
- **Rotación de credenciales de FedEx del historial:** pendiente de decisión del grupo.
- **Revisión de accesibilidad manual y pruebas con lector de pantalla:** no hay rastro en el repo. Hay una verificación automática de contraste (`frontend/scripts/check-contrast.mjs`).
- **Verificación visual en navegador** de la interfaz: la auditoría de escenarios indica que no se hizo (`docs/AUDITORIA_ESCENARIOS.md:260`).

## No verificado

- Los números son de una sola corrida local; el CI de `develop` estaba en verde a esa fecha.
