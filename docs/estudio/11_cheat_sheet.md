# 11. Cheat sheet (2 páginas)

## En 1 minuto
GenLab gestiona el recorrido de un estudio de exoma clínico, de la solicitud del médico al informe del bioinformático. Frontend React 19 + Vite + Tailwind v4, backend FastAPI (Python 3.12), base Postgres en Supabase. Lo externo entra por adaptadores con simulador y real (`INTEGRACION_*`). Lo atómico vive en funciones SQL.

## Página 1: qué es y cómo está hecho

**Roles (7):** administrador general, gerente médico, médico tratante, paciente, administrativo del laboratorio, transportista, bioinformático.

**Estados (12), en orden:** Creado, Pagado o Autorizado (o Rechazado), TurnoSacado, ListoParaRetirar, EnCaminoAlLaboratorioCentral, EnLaboratorioCentral, EnViajeACorea, EnElAreaDeBioinformatica, EnAnalisisPorUnBioinformatico, ResultadoDisponible. Pompe urgente (menos de 4 meses) es una marca, no un estado.

**Capas:** router (rol y HTTP) > servicio (reglas) > repositorio (Supabase) > adaptador (externo).

| Cosa | Dónde |
|---|---|
| Rutas del backend | `backend/app/main.py` (15 routers) |
| Roles y sesión | `backend/app/core/security.py` (`require_role`, línea 118) |
| Errores de negocio | `backend/app/core/errors.py` (409 por defecto; 503 módulo caído; 423 bloqueo) |
| Config y `INTEGRACION_*` | `backend/app/core/config.py` |
| Transiciones de estado | `backend/app/modules/presupuesto_pago/estado.py` |
| SQL completo | `supabase/schema.sql` |
| Pantallas por rol | `frontend/src/roles/pantallas.ts` (51 entradas) |
| Cliente HTTP | `frontend/src/lib/api.ts` |

**Reglas en SQL:** lote de 10 (`schema.sql:2118`); Pompe urgente cierra el lote (`:2361`); un solo lote abierto (`:272`); un transportista por provincia (`:63`).

**Seguridad:** token HS256 de 30 min, `SECRET_KEY` de 32 o más caracteres. Código por mail en dispositivo nuevo. Bloqueo a 5 intentos. RLS sin políticas y service role solo en el backend. El guard del frontend es comodidad, la barrera es el backend.

**Workers:** `reminder_worker` (recordatorios de turno) y `logistics_worker` (ruta diaria, 09:00 hora de Buenos Aires). Comandos: `python -m scripts.reminder_worker`, `python -m scripts.logistics_worker`.

## Página 2: integraciones, decisiones y límites

| Módulo | Real | Dato clave |
|---|---|---|
| APIGen, SNOMED, CDSS, Familiograma | Sí | Familiograma devuelve SVG, no PDF |
| Cupones | Sí | Un solo gerente médico por grupo (403 `gerente_distinto`); mitigado con `CUPONES_GERENTE_ID` |
| Obras sociales | Sí | Una escritura no se reintenta sola |
| Avisos, Optimización | Sí | Avisos alimenta mails y `/avisos` |
| FedEx | Sí | **Por consulta.** Con simulador, programar el retiro da 503 |
| Mercado Pago | Sí (prueba) | **Sin webhooks**, `MERCADOPAGO_USD_RATE` obligatorio, cuotas las maneja MP |
| ARCA | No | Solo simulador (`docs/ARCA_SIMULADO.md`) |
| Ministerio | No | Simulado en `logistics/ministry.py` |
| Chatbot | Sí | Edge Function de Supabase, contrato 2.0 |
| Tablero de BI (`dw`, `tablero-vue/`) | No aplica | Propio, no es un módulo de otro grupo; solo gerente médico y administrador general; `select dw.refresh();` a mano |

**Decisiones para defender (con su costo):**
1. Tarjetas en lugar del mapa: desvío D-1, motivo a confirmar.
2. Cuotas por Mercado Pago: sin estado por cuota (issue #88).
3. FedEx por consulta: el estado se refresca al consultar.
4. Estados atómicos en SQL: reglas duplicadas con Python.
5. Simuladores `INTEGRACION_*`: pueden diferir del servicio real.
6. Dos tableros: el operativo (React, SVG propio, API `/tablero`) y el de BI (#153: warehouse en estrella `dw`, API `/tablero-bi`, app Vue + ECharts). El warehouse se carga a mano, `tablero-vue/` no está en el CI ni tiene despliegue, y nada se comprobó con datos reales (D-15, motivos a confirmar).

**Qué NO está cubierto:** pruebas end to end de navegador; módulos de otros grupos en vivo; ejecución del SQL en el CI; pruebas de carga; límite general de pedidos; ARCA y Ministerio reales. Credenciales de FedEx viejas en el historial de git (commit `c91c2bf`): rotar.

**Calidad:** CI en cada PR: ruff y pytest (backend y chatbot); ESLint, Prettier, tsc, Vitest y build (frontend). Corrida del 13/12/2026: backend 2348 de 2348, chatbot 135 de 135, frontend 820 de 824 (4 dependen del locale de Windows; verdes en el CI).

**Para la demo:** `docs/Recorrido_demo.md`. En el frontend, `npm run demo`. El seed lee `SEED_*` del entorno de la terminal.

**Frase de cierre:** "Elegimos simplicidad y atomicidad donde el negocio no tolera errores, y simuladores donde dependíamos de otros. Sabemos qué no probamos y lo decimos."
