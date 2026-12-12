# Operación y despliegue

Este documento describe cómo operar GenLab y desplegarlo. Complementa a `docs/Despliegue.md` (pasos de Render y Vercel), que es su fuente, y está verificado contra `render.yaml`, `backend/Dockerfile.prod`, `frontend/vercel.json`, `backend/app/core/config.py` y `.env.example`. **Es solo documentación: no cambia código ni configuración.**

## 1. Destino de despliegue

El repo ya define el destino (`docs/Despliegue.md`, `render.yaml`, `frontend/vercel.json`):

| Parte | Dónde | Cómo |
|---|---|---|
| Frontend (React + Vite) | Vercel | Directorio raíz `frontend`, `npm ci` y `npm run build`, salida `dist` (`frontend/vercel.json`) |
| Backend (FastAPI) | Render, con Docker | `render.yaml` apunta a `backend/Dockerfile.prod`; health check en `/health` |
| Workers | Render (opcional, pagos) o una máquina propia | En `render.yaml` están comentados; también `docker compose --profile workers up` |
| Base de datos | Supabase | Compartida; el esquema se aplica a mano (sección 9) |
| Chatbot | Edge Function de Supabase | El backend la consume con `CHATBOT_URL` |

## 2. Tabla de integraciones (`INTEGRACION_*`)

"Default en el código" es el valor de `backend/app/core/config.py`. "Valor en `.env.example`" es el de la plantilla (sin cambios en esta etapa). "Cliente real" significa que el adaptador de `backend/app/integrations/` tiene el cliente implementado y probado con HTTP simulado (`backend/tests/test_real_integrations.py` y archivos `test_*_real.py`); **ninguno se probó en vivo contra el servicio de otro grupo en esta revisión** (a confirmar con el grupo).

| Módulo | ¿Cliente real? | Default en el código | Valor en `.env.example` | Cómo se activa | Credenciales | Límites conocidos |
|---|---|---|---|---|---|---|
| APIGen (`INTEGRACION_APIGEN`) | Sí, completo (`apigen.py`) | simulador | simulador | `INTEGRACION_APIGEN=real` y reiniciar | `APIGEN_URL` (termina en `/rest/v1`), `APIGEN_APIKEY` | Sin prueba en vivo |
| SNOMED (`INTEGRACION_SNOMED`) | Sí | simulador | simulador | `=real` | `SNOMED_URL` (endpoint completo), `SNOMED_APIKEY` | Cabecera `x-region` fija `us-east-1`; mínimo de caracteres para buscar |
| CDSS (`INTEGRACION_CDSS`) | Sí | simulador | simulador | `=real` | `CDSS_URL` (termina en `/api/v1`), `CDSS_APIKEY` | Estrategia única por grupo, se fija antes de cada consulta; el primer pedido en frío puede tardar unos 28 s |
| Familiograma (`INTEGRACION_FAMILIOGRAMA`) | Sí | simulador | simulador | `=real` | `FAMILIOGRAMA_URL`, `FAMILIOGRAMA_APIKEY` | Devuelve SVG, no PDF; no se guarda; la regla de sospecha se activa con un checkbox (`mark_suspicions`) |
| Cupones (`INTEGRACION_CUPONES`) | Sí | simulador | simulador | `=real` | `CUPONES_URL`, `CUPONES_APIKEY`, opcional `CUPONES_GERENTE_ID` | El módulo registra un solo gerente por grupo; `CUPONES_GERENTE_ID` hace que se mande siempre ese (`integrations/cupones.py`, función `_gerente`). Un paciente puede tener un solo cupón por grupo |
| Obras sociales (`INTEGRACION_OBRAS_SOCIALES`) | Sí | simulador | simulador | `=real` | `OBRAS_SOCIALES_URL`, `OBRAS_SOCIALES_APIKEY` | Las URL de simulación del módulo llevan un token secreto; las escrituras no se reintentan solas |
| Avisos (`INTEGRACION_AVISOS`) | Sí | simulador | simulador | `=real` | `AVISOS_URL`, `AVISOS_API_KEY` | Con el módulo caído, algunas altas pueden fallar (a confirmar, ver `docs/Informe_nuevos_requerimientos_GenLab.md`, MA7) |
| Optimización de recorrido (`INTEGRACION_OPTIMIZACION_RECORRIDO`) | Sí | simulador | simulador | `=real` | `OPTIMIZACION_RECORRIDO_URL` | Lo usa el `logistics_worker` |
| FedEx (`INTEGRACION_FEDEX`) | Sí | **simulador** | **real** | Ya está en `real` en la plantilla | `FEDEX_URL`, `FEDEX_USERNAME`, `FEDEX_PASSWORD` | `real` programa un retiro real en FedEx. **FedEx solo opera en modo real y por consulta**: con `simulador`, programar el retiro responde 503 `fedex_real_integration_required` (`backend/app/modules/logistics/service.py:608`) y consultar el estado falla (`:711`) |
| Mercado Pago (`INTEGRACION_MERCADOPAGO`) | Sí (ambiente de prueba) | simulador | simulador | `=real` | `MERCADOPAGO_ACCESS_TOKEN`, `MERCADOPAGO_USD_RATE` (obligatoria), `MERCADOPAGO_CURRENCY_ID`, `MERCADOPAGO_MAX_INSTALLMENTS`, `FRONTEND_URL` | Sin webhooks: se consulta el pago por id; con `real` sin `MERCADOPAGO_USD_RATE` el backend no arranca; el pago simulado se rechaza con Mercado Pago real |
| ARCA (`INTEGRACION_ARCA`) | **No** | simulador | simulador | No se puede: `=real` responde que no está implementado (`ArcaError`) | ninguna | Simulado: no hay CUIT ni certificado de homologación (`docs/ARCA_SIMULADO.md`, issue #93) |
| Ministerio de Salud (`INTEGRACION_MINISTERIO_SALUD`) | **No** | simulador | simulador | No se puede (`NotImplementedError`) | ninguna | Simulado por decisión de la especificación (`Especificacion_requerimientos_GenLab.md:34`). La simulación que se usa vive en `modules/logistics/ministry.py` y no depende de esta variable |
| Chatbot (`CHATBOT_INTEGRATION`) | Sí | simulador | simulador | `=real` | `CHATBOT_URL`, `CHATBOT_APIKEY`, `CHATBOT_TOKEN` (secretos del servidor) | Contrato 2.0 en `docs/Contrato_API_Chatbot.md`; no se modifica en esta etapa |

### A decidir (no se cambió nada)

Integraciones con **cliente real implementado** cuyo valor en `.env.example` **no es `real`**: APIGen, SNOMED, CDSS, Familiograma, Cupones, Obras sociales, Avisos, Optimización de recorrido, Mercado Pago y Chatbot. Decidir, módulo por módulo, cuáles quedan en `real` en el entorno desplegado (y cuáles credenciales hay que cargar). Notas para esa decisión:

- La plantilla es para desarrollo local. El entorno desplegado se define con variables en Render, no con `.env.example`.
- `render.yaml` solo fija `INTEGRACION_MERCADOPAGO=real` y `DEV_AUTH=false`. **No fija `INTEGRACION_FEDEX`**, así que en Render, FedEx queda en el default del código (`simulador`) y el flujo del lote a Corea responde 503 hasta que se agreguen `INTEGRACION_FEDEX=real` y `FEDEX_*` en el panel. Es una discrepancia entre `render.yaml` y la plantilla para resolver.
- `.env.example` trae `MERCADOPAGO_USD_RATE=1`. Al copiar la plantilla a un `.env` con `INTEGRACION_MERCADOPAGO=real`, el validador no falla (la variable figura como definida) y se cobraría 1 peso por dólar. El comentario de la plantilla sugiere 1000 para la demo. Definir el valor correcto antes de activar Mercado Pago real.
- El default del código para FedEx es `simulador`, pero la plantilla lo trae en `real`: quien despliega sin la plantilla obtiene un comportamiento distinto.

## 3. Variables de entorno

La lista completa y comentada está en `.env.example` (raíz del repo). Grupos: Supabase (`SUPABASE_URL`, `SUPABASE_KEY`, `SUPABASE_SERVICE_ROLE_KEY`), sesión (`SECRET_KEY`, `SESSION_EXPIRE_MINUTES`, `MAX_FAILED_ATTEMPTS`, `CODE_EXPIRE_MINUTES`), CORS (`CORS_ORIGINS`), integraciones (sección 2), logística (`LOGISTICS_GENERATION_TIME`, `LOGISTICS_TIMEZONE`, `LOGISTICS_INTERVAL_SECONDS`), Mercado Pago, `FRONTEND_URL` y `VITE_API_URL` (frontend). El seed usa además `SEED_*` (ver `README.md`).

`SECRET_KEY` debe tener al menos 32 caracteres (si no, el backend no puede firmar sesiones). En Render, `render.yaml` la genera (`generateValue: true`). Generar una propia: `python -c "import secrets; print(secrets.token_urlsafe(48))"`.

## 4. Credenciales y secretos

- Nunca se versionan. Viven en el panel de Render (`sync: false` en `render.yaml`), en Vercel (solo `VITE_*`, que son públicas) y en el `.env` local, que está ignorado por git.
- La `SUPABASE_SERVICE_ROLE_KEY` es de uso exclusivo del backend. El frontend no recibe ninguna clave de Supabase ni del chatbot.
- **Credenciales viejas de FedEx en el historial de git:** estuvieron en `.env.example` entre los commits `c91c2bf` (08/12/2026) y `fbfd800` (09/12/2026, PR #145). Rotarlas con quien administra esa cuenta antes de hacer público el repo.
- Usar siempre placeholders en documentos y ejemplos.

## 5. Workers

| Worker | Comando | Qué hace |
|---|---|---|
| Recordatorios | `python -m scripts.reminder_worker` (opciones `--once`, `--dry-run`, `--appointment-id`, `--interval`) | Envía los recordatorios de turno que vencen |
| Logística | `python -m scripts.logistics_worker` (opción `--interval`, `--once`, `--dry-run`) | Genera la ruta diaria de cada transportista a la hora de `LOGISTICS_GENERATION_TIME` |

Son procesos de larga duración: no pueden correr en Vercel. Opciones: descomentar los bloques `worker` de `render.yaml` (instancia paga), o `docker compose --profile workers up` en una máquina propia (`docker-compose.yml`, con `restart: unless-stopped`). Si no hacen falta para la demo se dejan apagados (`docs/Despliegue.md`, sección 4). Necesitan el mismo `.env` o las mismas variables que el backend.

## 6. Build del frontend

`npm ci && npm run build` dentro de `frontend/` (el script ejecuta `tsc --noEmit && vite build` y deja el resultado en `dist/`). `VITE_API_URL` y `VITE_DEV_AUTH` se incrustan al compilar: si cambia la URL del backend hay que volver a compilar y desplegar. `VITE_DEV_AUTH` debe ser `false` o no estar definida en producción. El `rewrite` de `frontend/vercel.json` evita el 404 al recargar rutas como `/ingresar`.

## 7. Arranque del backend, health y CORS

- **Comando de arranque** (de `backend/Dockerfile.prod`): `uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}`, sin `--reload`. Render inyecta `PORT`.
- **Health:** `GET /health` devuelve `{"estado":"ok"}` (`backend/app/main.py`). `render.yaml` lo usa como `healthCheckPath`. No refleja el estado de las integraciones externas.
- **CORS:** `CORS_ORIGINS` con la URL del frontend, sin barra final; admite varias separadas por coma (`core/config.py`, `cors_origins_lista`). Sin ella, el navegador bloquea todas las llamadas. `FRONTEND_URL` debe ser la misma URL: Mercado Pago vuelve a ella.
- **`DEV_AUTH=false`:** obligatorio en cualquier entorno real. Con `true` el backend acepta `X-Dev-Role` sin contraseña (`core/dev_auth.py`). Está en `false` en `render.yaml` y en la plantilla. Si queda activo, el backend lo advierte en el log al arrancar.
- Render en plan gratuito duerme el servicio: despertarlo (`/health`) antes de una demo.

## 8. Cómo desplegar (resumen)

1. Aplicar `supabase/schema.sql` en la base (primera vez, a mano, ver sección 9) y crear el primer administrador general con el SQL de la cabecera del archivo.
2. Render: New > Blueprint, elegir el repo, cargar los secretos, fijar `DEV_AUTH=false`. Verificar `/health`.
3. Vercel: importar el repo con directorio raíz `frontend`, cargar `VITE_API_URL` y `VITE_DEV_AUTH=false`, desplegar.
4. Volver a Render y cargar `CORS_ORIGINS` y `FRONTEND_URL` con la URL de Vercel.
5. Decidir las integraciones reales (sección 2) y cargar sus credenciales.
6. Si hacen falta, levantar los workers.

## 9. Probar `schema.sql` en una base descartable

**Nunca contra la base compartida.** `schema.sql` es re-ejecutable (`if not exists`), pero igual conviene ensayarlo antes de tocar la base de todos. Procedimiento propuesto (**no ejecutado** en esta revisión: el demonio de Docker no estaba disponible; a confirmar con el grupo):

Opción A, un proyecto de Supabase nuevo y descartable: crear el proyecto, pegar `supabase/schema.sql` en el SQL Editor, ejecutar, revisar que no haya errores y borrar el proyecto.

Opción B, un Postgres local con el esquema `auth` simulado. El esquema referencia `auth.users` y los roles `anon` y `authenticated`, así que hay que crearlos antes (bloque manual para una base **local** vacía):

```sql
create schema if not exists auth;
create table if not exists auth.users (id uuid primary key);
do $$ begin
  if not exists (select 1 from pg_roles where rolname = 'anon') then create role anon; end if;
  if not exists (select 1 from pg_roles where rolname = 'authenticated') then create role authenticated; end if;
end $$;
```

Luego ejecutar `supabase/schema.sql` completo dos veces (la segunda verifica que se puede repetir). Con Docker: un contenedor `postgres:16` con una contraseña de prueba y el puerto en `localhost`, y `psql -f supabase/schema.sql`. Si alguna sentencia depende de extensiones de Supabase, el error indicará cuál. Qué probar después: que existan las funciones (`change_study_state_atomic`, etc.), que `tests/test_schema.py` siga verde y, si se quiere, correr el backend contra esa base con `SUPABASE_URL` local (a confirmar si el cliente de Supabase lo admite sin PostgREST).

Si el esquema cambia (nuevas columnas o funciones), el cambio va como bloque SQL manual y se refleja en `supabase/schema.sql`.

## 10. Rollback

- **Backend (Render):** volver al deploy anterior desde el panel (Deploys > Rollback), o redesplegar un commit anterior. Los cambios de variables de entorno se revierten volviendo a cargar el valor previo.
- **Frontend (Vercel):** Deployments > promover un deploy anterior. Como `VITE_*` se incrusta al compilar, el deploy anterior ya trae su URL de backend.
- **Base de datos:** no hay migraciones versionadas (`backend/alembic/` está vacío). Los cambios son SQL manual idempotente. Antes de aplicar un cambio, hacer una copia (backup de Supabase) y escribir su SQL inverso. No hay automatización de rollback de esquema (a confirmar con el grupo cómo se maneja).
- **Integraciones:** volver `INTEGRACION_<MODULO>` a `simulador` y reiniciar es el rollback de un módulo que falla. Excepción: FedEx, cuyo flujo exige `real` (ver sección 2).
- **Código:** `git revert` del merge en `main` y redesplegar. Con un merge commit `--no-ff` es un único `git revert -m 1 <merge>` (ver `docs/Checklist_release.md`).

## 11. Límites conocidos de la operación

- FedEx solo opera en modo real y por consulta (desvío D-3 en `docs/Desvios.md`).
- Mercado Pago sin webhooks; `MERCADOPAGO_USD_RATE` obligatoria con `real`.
- Cupones: un solo gerente médico por grupo en el módulo externo; mitigado con `CUPONES_GERENTE_ID`.
- ARCA y Ministerio de Salud simulados (sin cliente real).
- El CI no despliega ni ejecuta el SQL.
- Ningún módulo de otro grupo se probó en vivo.
