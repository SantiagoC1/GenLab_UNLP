# 02. Arquitectura

## En 1 minuto

El navegador (React) habla por HTTP con un único backend FastAPI, que organiza el código en módulos por área. Cada módulo tiene **router** (HTTP y permisos), **servicio** (reglas del negocio) y **repositorio** (acceso a datos en Supabase). Lo que está fuera de nuestro control (otros grupos, Mercado Pago, FedEx) entra por **adaptadores** en `backend/app/integrations/`, cada uno con un simulador y un cliente real que se elige con `INTEGRACION_<MODULO>`. La base es Postgres en Supabase. Los cambios que tienen que ser todo o nada (estado del estudio, lotes, retiro de FedEx, análisis) se hacen con funciones SQL (RPC), así que dos pedidos simultáneos no pueden dejar datos a medias.

## Diagrama

```mermaid
flowchart LR
    subgraph Cliente
      FE["Frontend React<br/>(Vercel)"]
    end
    subgraph Backend["Backend FastAPI (Render)"]
      R["Routers<br/>modules/*/router.py"]
      S["Servicios<br/>servicio.py / service.py"]
      REPO["Repositorios<br/>repositorio_supabase.py"]
      ADP["Adaptadores<br/>integrations/*.py"]
      W1["reminder_worker"]
      W2["logistics_worker"]
    end
    subgraph Supabase
      DB[("Postgres<br/>tablas + RPC + triggers")]
      AUTH["Auth (código por mail)"]
      EF["Edge Function chat"]
    end
    EXT["Módulos externos<br/>APIGen, SNOMED, CDSS, Familiograma,<br/>Cupones, Obras sociales, Avisos,<br/>Optimización, FedEx"]
    MP["Mercado Pago"]

    FE -->|"HTTP + Bearer"| R
    R --> S --> REPO --> DB
    S --> ADP --> EXT
    ADP --> MP
    R --> AUTH
    R -->|"CHATBOT_URL"| EF
    W1 --> S
    W2 --> S
```

Fuentes: `backend/app/main.py` (routers), `docs/Despliegue.md` (dónde corre cada parte), `backend/app/modules/chatbot/router.py` y `backend/app/integrations/chatbot.py` (chatbot).

## Capas del backend

| Capa | Qué hace | Ejemplo real |
|---|---|---|
| Router | recibe HTTP, valida el rol, arma el servicio con `Depends` | `backend/app/modules/presupuesto_pago/router.py:56-123` |
| Servicio | aplica las reglas; lanza `BusinessRuleError` | `backend/app/modules/presupuesto_pago/servicio.py` (clase `PresupuestoServicio`) |
| Repositorio | interfaz abstracta más implementaciones | `repositorio.py` (`RepositorioEstudios`, línea 100), `repositorio_supabase.py` y `repositorio_memoria.py` |
| Adaptador | habla con un sistema externo | `backend/app/integrations/mercadopago.py` (`MercadoPagoIntegracion`, `MercadoPagoReal`, `MercadoPagoSimulador`) |

Detalle importante: `obtener_repositorio()` de `presupuesto_pago/repositorio.py:184` devuelve hoy el de Supabase. El de memoria (`repositorio_memoria.py`) se usa en los tests. Otros módulos (`turnos`, `cupones`, `avisos`) siguen el mismo patrón con `repositorio.py`, `repositorio_memoria.py` y `repositorio_supabase.py`.

## Catálogo de estados del estudio

Definidos en `backend/app/core/enums.py` (`EstadoEstudio`), con la tabla de transiciones en `backend/app/modules/presupuesto_pago/estado.py:12-30`. La base repite la misma validación dentro de `change_study_state_atomic` (`supabase/schema.sql:1586`), y `studies.state` tiene un `CHECK` con los 12 valores (`schema.sql:284`). Los tests `backend/tests/test_enums.py` y `backend/tests/test_schema.py` y el comentario de la cabecera de `schema.sql` (línea 12) piden que coincidan.

| Estado | Pasa a | Quién lo provoca (verificado en código) |
|---|---|---|
| Creado | Pagado, Autorizado, Rechazado | Alta del estudio por el médico (`consulta_medica/service.py`); pago (`presupuesto_pago/paciente.py:279`, `mercadopago.py:206`); autorización o rechazo de la obra social (`presupuesto_pago/autorizacion.py:193` y `:219`) |
| Rechazado | Autorizado | Reautorización con demanda (`autorizacion.py`) |
| Pagado, Autorizado | TurnoSacado | El paciente saca turno (`turnos/servicio.py:149`) |
| TurnoSacado | Pagado, Autorizado (cancelación), ListoParaRetirar, TurnoSacado (remuestreo) | Cancelación del turno (`turnos/servicio.py:201`) y recepción de la muestra (`turnos/servicio.py:320`); remuestreo (`turnos/remuestreos.py:122`, RPC `register_study_resampling_atomic`) |
| ListoParaRetirar | EnCaminoAlLaboratorioCentral | El transportista confirma el retiro (RPC `register_route_pickup`, `schema.sql:1729`) |
| EnCaminoAlLaboratorioCentral | EnLaboratorioCentral | El transportista confirma la entrega (RPC `register_route_delivery`, `schema.sql:2093`) |
| EnLaboratorioCentral | EnViajeACorea | FedEx retira el lote (RPC `confirm_fedex_collection`, `schema.sql:2770`) |
| EnViajeACorea | EnElAreaDeBioinformatica o TurnoSacado | Carga de datos crudos (RPC `attach_study_raw_data`, `schema.sql:3264`) o remuestreo pedido por el administrativo |
| EnElAreaDeBioinformatica | EnAnalisisPorUnBioinformatico o TurnoSacado | Un bioinformático toma el estudio (RPC `assign_study_analysis`, `schema.sql:3160`) |
| EnAnalisisPorUnBioinformatico | ResultadoDisponible o TurnoSacado | Cierre del análisis (RPC `complete_study_analysis`, `schema.sql:3336`) o ADN insuficiente |
| ResultadoDisponible | (ninguno) | Estado final. Un reanálisis es una solicitud aparte (`reanalysis_requests`, RPC `request_study_reanalysis`, `schema.sql:3920`) |

"Pompe urgente" no es un estado: es la marca `studies.pompe_urgent` (`schema.sql:289`), que se calcula al dar de alta el estudio (`consulta_medica/service.py:228-234`: Pompe y menos de 4 meses, con `POMPE_URGENT_MONTHS = 4` en la línea 25).

La tabla `study_state_history` guarda cada cambio (de qué estado a cuál, cuándo, quién). La usa el tablero para medir tiempos.

## Atomicidad por RPC

`backend/app/modules/consulta_medica/repository.py:211-223` llama a `change_study_state_atomic` con `supabase_admin.rpc(...)`. Esa función SQL (`schema.sql:1586`) valida la transición, actualiza `studies.state` y escribe `study_state_history` en la misma transacción. Otras RPC relevantes:

| RPC | Para qué | Línea en `schema.sql` |
|---|---|---|
| `create_daily_route` | arma la ruta diaria del transportista | 1245 |
| `register_route_pickup` / `register_route_delivery` | retiro y entrega de muestras | 1729 / 2093 |
| `begin_batch_authorization`, `authorize_batch_atomic`, `fail_batch_authorization` | autorización del lote (permiso del Ministerio simulado) | 4141, 4198, 4310 |
| `begin_fedex_pickup_request`, `complete_...`, `fail_...`, `confirm_fedex_collection` | retiro de FedEx en dos fases | 2589, 2676, 2721, 2770 |
| `register_study_resampling_atomic` | remuestreo | 3515 (la definición vigente, hay una anterior en 2424) |
| `attach_study_raw_data`, `assign_study_analysis`, `register_analysis_variant`, `complete_study_analysis` | análisis | 3264, 3160, 2972, 3336 |
| `register_notification_delivery_atomic` | avisos sin duplicar (clave de idempotencia) | 4382 |

Las funciones críticas usan `pg_advisory_xact_lock` (por ejemplo `schema.sql` dentro de `register_route_delivery`) para serializar la logística. Hay 41 usos de `FOR UPDATE` o locks asesores en el archivo.

## Reglas que viven en SQL

- **Lote de 10.** En `register_route_delivery`, `v_batch_capacity constant integer := 10` (`schema.sql:2118`). Cuando el lote abierto llega a 10 estudios pasa a `Cerrado` con `closure_reason = 'capacity'` (`schema.sql` cerca de 2378).
- **Cierre por Pompe urgente.** En la misma función, si el estudio recién asignado tiene `pompe_urgent`, el lote se cierra de inmediato con `closure_reason = 'pompe_urgent'` (`schema.sql:2361-2368`). Después el backend avisa a los administrativos (`logistics/service.py:265-285`).
- **Un solo lote abierto a la vez.** Índice único parcial `batches_one_open` (`schema.sql:272`).
- **Un transportista por provincia.** Índice `users_one_carrier_per_province` (`schema.sql:63`).
- **Un turno por horario y un turno activo por estudio.** Índices `appointments_one_per_slot` y `appointments_one_active_per_study` (`schema.sql:460-462`).
- **Un análisis abierto por estudio.** `analyses_one_open_per_study` (`schema.sql:544`).

## Workers y notificaciones

| Proceso | Qué hace | Archivo | Frecuencia |
|---|---|---|---|
| `reminder_worker` | envía los recordatorios de turno que vencen (`AppointmentReminderService`) | `backend/scripts/reminder_worker.py`, `modules/turnos/reminders.py` | cada 60 s por defecto (`--interval`); admite `--once` y `--dry-run` |
| `logistics_worker` | genera la ruta diaria por transportista y avisa | `backend/scripts/logistics_worker.py`, `modules/logistics/scheduler.py` | consulta cada `LOGISTICS_INTERVAL_SECONDS` (60); la hora de generación es `LOGISTICS_GENERATION_TIME` (09:00, zona `America/Argentina/Buenos_Aires`, `core/config.py`) |

Se corren con `python -m scripts.reminder_worker` y `python -m scripts.logistics_worker`, o con `docker compose --profile workers up` (`docker-compose.yml`).

Las notificaciones pasan por `AvisosIntegracion` (`integrations/avisos.py`) y quedan registradas: `notifications` (las que ve el usuario en `/avisos`) y `notification_deliveries` (cada envío por mail, con clave de idempotencia para no duplicar, `schema.sql:1084`).

## Segundo tablero: warehouse y app Vue (#153)

Además del tablero operativo (React, `modules/tablero/`, lee las tablas de `public`), hay un tablero de BI con otra ruta de datos. `dw.refresh()` (SQL, a mano) copia `public.*` al esquema `dw` en forma de estrella (`supabase/warehouse.sql`); `modules/tablero_bi/` lee la vista `dw.v_study` con la service role (`repository.py:17-19`) y calcula las métricas en Python; `tablero-vue/` (Vue 3 + ECharts, puerto 5174) las dibuja. Es una app aparte del frontend React, con su propio login contra el mismo `/acceso/login`. Detalle en `docs/estudio/12_tablero_bi.md`.

## Preguntas típicas

- *¿Por qué RPC en vez de varias llamadas desde Python?* Porque con la service role cada llamada es una transacción distinta. Si el proceso se cae entre dos, el estudio queda en un estado y el historial en otro. La función SQL lo hace en una sola transacción.
- *¿Por qué dos validaciones de transición (Python y SQL)?* Python da el mensaje claro y evita ir a la base; SQL garantiza la regla aunque otro código llame directo. Costo: hay que mantener las dos tablas iguales (ver `07_decisiones_y_alternativas.md`).
