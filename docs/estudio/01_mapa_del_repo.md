# 01. Mapa del repo

## En 1 minuto

GenLab es un monorepo con cuatro piezas: `backend/` (FastAPI, Python 3.12), `frontend/` (React 19 + Vite + Tailwind v4), `supabase/` (el SQL de la base y la Edge Function del chatbot) y `chatbot/` (un FastAPI heredado, versión 1.0). Una request entra por el navegador, `frontend/src/lib/api.ts` le pega al backend, `backend/app/main.py` la manda al router del módulo, el router valida el rol, el servicio aplica las reglas y el repositorio habla con Supabase. Las reglas que no pueden fallar a medias (cambios de estado, lotes) viven en funciones SQL de `supabase/schema.sql`.

## Árbol comentado

```
.
├── backend/
│   ├── app/
│   │   ├── main.py              crea la app, CORS, handlers de error, /health y registra los 15 routers
│   │   ├── core/                config.py (variables de entorno), security.py (sesión y roles),
│   │   │                        errors.py (errores de negocio), enums.py (estados y roles),
│   │   │                        dev_auth.py (bypass solo desarrollo), resilient_http.py
│   │   ├── modules/             un paquete por área del negocio (tabla de abajo)
│   │   ├── integrations/        un adaptador por módulo externo, con simulador y cliente real
│   │   ├── documentos/          PDFs con la marca GenLab (brand.py, pdf.py, qr.py)
│   │   └── dev_demo.py          datos en memoria, solo con DEV_AUTH=true y DEV_SEED_DEMO=true
│   ├── scripts/                 reminder_worker.py, logistics_worker.py, seed.py, seed_timeline.py
│   ├── tests/                   pytest; fakes.py y fake_supabase.py reemplazan servicios y base
│   ├── Dockerfile / Dockerfile.prod
│   └── alembic/ y app/models/   vacíos (candidatos a código muerto, ver la lista de la etapa 2)
├── frontend/
│   ├── src/main.tsx             arranque: providers de React Query, Router, rol y toasts
│   ├── src/App.tsx              rutas públicas y protegidas
│   ├── src/roles/               una carpeta por rol; pantallas.ts lista todas las pantallas
│   ├── src/components/          componentes compartidos; components/ui/ es el kit de UX
│   ├── src/lib/                 cliente HTTP (api.ts), sesión, tema, funciones por módulo
│   └── vercel.json              despliegue del frontend
├── supabase/
│   ├── schema.sql               todas las tablas, índices, RPC y triggers (4529 líneas)
│   ├── pathology_functions.sql  funciones de patologías
│   ├── chatbot.sql              tablas del chatbot
│   ├── warehouse.sql            esquema dw (modelo estrella) del tablero de BI; se ejecuta aparte, después de schema.sql
│   └── functions/chat           Edge Function del chatbot (contrato 2.0)
├── tablero-vue/                 tablero de BI: Vue 3 + Vite + ECharts, app aparte (puerto 5174), sin CI
├── chatbot/                     FastAPI 1.0 heredado (sigue en CI y docker-compose)
├── docs/                        especificación, escenarios, casos de prueba, auditoría, demo
├── tools/                       crear_issues.py e issues.json
├── .github/workflows/ci.yml     CI: backend, chatbot y frontend
├── docker-compose.yml           backend, chatbot, frontend y (perfil workers) los dos workers
├── render.yaml                  blueprint de Render para el backend
└── Makefile                     up, down, test, lint, seed
```

## Paquetes de `backend/app/modules/`

| Paquete | Qué hace | Router |
|---|---|---|
| `acceso` | registro, alta por el administrador, login con código, bloqueo | `modules/acceso/router.py` |
| `config_medica` | patologías y estrategia del CDSS | `modules/config_medica/router.py` |
| `consulta_medica` | pacientes y estudios, SNOMED, CDSS, alta del estudio | `modules/consulta_medica/router.py` |
| `familiograma` | familiares y generación del familiograma | `modules/familiograma/router.py` |
| `historia_clinica` | historia clínica y permisos de acceso de médicos | `modules/historia_clinica/router.py` |
| `presupuesto_pago` | presupuesto, cobertura, cupón, pago, Mercado Pago, autorizaciones | `modules/presupuesto_pago/router.py` |
| `cupones` | generar y asignar cupones | `modules/cupones/router.py` |
| `facturacion` | comprobante simulado de ARCA | `modules/facturacion/router.py` |
| `turnos` | turnos, muestras, remuestreos, recordatorios | `modules/turnos/router.py` |
| `logistics` | ruta diaria, lotes, permiso, retiro de FedEx | `modules/logistics/router.py` |
| `bioinformatica` | datos crudos, análisis, variantes, resultado, reanálisis | `modules/bioinformatica/router.py` |
| `tablero_bi` | tablero de BI: lee el warehouse (`dw`) y calcula métricas por filtro y dimensión | `modules/tablero_bi/router.py` |
| `avisos` | avisos dentro de la plataforma y por mail | `modules/avisos/router.py` |
| `chatbot` | reenvía las consultas del paciente al chatbot | `modules/chatbot/router.py` |
| `auditoria` | registro de cambios (`audit_log`) | `modules/auditoria/router.py` |
| `tablero` | indicadores para gerencia | `modules/tablero/router.py` |

Nota: existen dos carpetas parecidas, `modules/logistics/` (la que usa `main.py`) y `modules/logistica/` (vacía en este árbol de trabajo). La primera es la real.

## Por dónde entra una request (ejemplo: el paciente paga)

1. **Navegador.** Una pantalla de `frontend/src/roles/paciente/` llama a una función de `frontend/src/lib/` (por ejemplo `lib/presupuesto.ts`), que usa `api()` de `frontend/src/lib/api.ts:60`. `api()` agrega `Authorization: Bearer <token>` desde la sesión (`lib/session.ts`).
2. **CORS.** `backend/app/main.py` aplica `CORSMiddleware` con `CORS_ORIGINS`.
3. **Router.** FastAPI elige la ruta, por ejemplo en `backend/app/modules/presupuesto_pago/router.py`. La dependencia `require_role(Rol.PACIENTE)` (`router.py:63`) llama a `get_current_user` y `get_session_user` en `backend/app/core/security.py`, que decodifica el token y carga el usuario.
4. **Servicio.** El router arma el servicio con `Depends` (`router.py:80-108`) y le pasa repositorio e integraciones. El servicio (`paciente.py`, `mercadopago.py`) aplica las reglas del negocio.
5. **Repositorio.** `repositorio_supabase.py` lee y escribe en Supabase. Los cambios de estado pasan por `change_study_state`, que llama a la función SQL `change_study_state_atomic` (`supabase/schema.sql:1586`).
6. **Integración externa.** Si hace falta (Mercado Pago, obras sociales, cupones), el servicio usa el adaptador de `app/integrations/`, que según `INTEGRACION_*` es el simulador o el cliente real.
7. **Respuesta o error.** Si una regla falla, el servicio lanza un `BusinessRuleError` (`core/errors.py`) y el handler responde `{"detalle": "...", "code": "..."}`. El frontend lo convierte en `ApiError` (`api.ts:17`) y muestra el mensaje con `errorMessage` (`api.ts:131`).

## Qué mirar primero si te preguntan

- Para estados: `backend/app/core/enums.py` y `backend/app/modules/presupuesto_pago/estado.py`.
- Para seguridad: `backend/app/core/security.py`.
- Para integraciones: `backend/app/integrations/` y `backend/app/core/config.py`.
- Para pantallas por rol: `frontend/src/roles/pantallas.ts`.

## No verificado

- El contenido exacto de `backend/app/modules/logistica/` (aparece vacío; a confirmar con el grupo si se puede borrar).
