# 12. Tablero de BI

Verificado contra el código de `develop` `827cc9a` (PR #153, Agustín Mazzoni, 13/12/2026). El informe que dejó el autor no está en el repo: cada afirmación se comprobó en los archivos que se citan. Lo que se ejecutó: las pruebas (`backend/tests/test_tablero_bi.py`, `tablero-vue/`). Lo que **no** se ejecutó: el SQL contra Supabase ni la pantalla con datos reales (ver `docs/Pendientes.md`).

## En 1 minuto

Es un segundo tablero para el gerente médico y el administrador general. Los datos no salen de las tablas operativas sino de un **data warehouse** con modelo estrella (esquema `dw` de Supabase), que se carga a mano con `select dw.refresh();`. El backend lo expone en `/tablero-bi/*` y lo dibuja una **app Vue 3 aparte** (`tablero-vue/`, ECharts, puerto 5174). No es una integración con otro grupo: es código nuestro.

## Qué muestra

- **Tarjetas** (`tablero-vue/src/components/KpiCards.vue`): estudios, presupuestado y cobrado (USD), descuento por cupones, días de solicitud a resultado, tasa de rechazo, tasa de remuestreo, estudios Pompe urgente y genes promedio. Las calcula `metrics_of` (`backend/app/modules/tablero_bi/service.py:86`).
- **Evolución en el tiempo** con **drill down**: años, clic en un año para ver sus meses, clic en un mes para ver sus días (`DashboardView.vue:129`, `lib/range.ts`).
- **Gráficos por dimensión**: patología (torta), médico, obra social y estado del circuito.
- **Detalle** de estudios paginado (hasta 200 por página, `router.py:20`).
- **Filtros**: desde, hasta, médico y patología (`router.py:31-40`) y la fecha de la última carga del warehouse (`/tablero-bi/ultima-carga`).
- Tema claro y oscuro (`lib/theme.ts`; el inicial sigue la preferencia del sistema).

## De dónde saca los datos

```
public.* (tablas operativas)
   |  select dw.refresh();   (a mano, en Supabase)
   v
dw.* (estrella)  ->  dw.v_study (una fila por estudio, con todo unido)
   |  supabase_admin.schema("dw")   (service role)
   v
backend/app/modules/tablero_bi/  ->  /tablero-bi/*  ->  tablero-vue/ (ECharts)
```

Son datos **reales de la base** (no hay simulador): lo que haya en `public.*` al momento de la última carga. No hay variable de integración ni simulador. Ojo: el warehouse no se actualiza solo, por lo que el tablero puede estar atrasado respecto de la plataforma.

## Cómo está armado

**Warehouse** (`supabase/warehouse.sql`, 311 líneas, archivo aparte de `schema.sql`):

- Hecho `dw.fact_study`, una fila por estudio (`:86`), con métricas: presupuesto, cobrado, descuento por cupón, cantidad de genes, días hasta el resultado y tres marcas (Pompe urgente, rechazado, con remuestreo).
- Dimensiones: `dim_date` (2024 a 2030, `:36`), `dim_patient`, `dim_doctor`, `dim_pathology`, `dim_insurer` ("Particular" si no hay obra social), `dim_state` (los 12 estados del circuito, con su orden).
- Puente `bridge_study_pathology` (un estudio, varias patologías) y registro de cargas `dw.load_log`.
- Vista `dw.v_study` (`:255`): lo único que lee el backend, además de las dimensiones de los filtros.
- Reglas de negocio que quedan fijadas en el ETL (`:177-231`): el cobrado cuenta solo pagos reales (no los asientos `obra_social...`); obra social y rechazo salen de la autorización más reciente; el día del resultado es el último paso a `ResultadoDisponible` del historial de estados; el día se toma en hora de Buenos Aires.
- Permisos (`:304-311`): se revoca todo a `anon` y `authenticated`; solo la service role lee y ejecuta `dw.refresh()`.

**ETL** (`dw.refresh()`, `:138`): actualiza las dimensiones sin borrar (upsert), trunca y recarga los hechos y el puente, aborta si `fact_study` no tiene tantas filas como `studies` (`:239-242`) y deja una fila en `dw.load_log`. Es una función de Postgres: corre en una sola transacción. Reejecutarla con los mismos datos debería dar el mismo resultado (se lee del SQL; **no se ejecutó**).

**Backend** (`backend/app/modules/tablero_bi/`): `router.py` (prefijo `/tablero-bi`, solo gerente médico y administrador general, `:24-28`; endpoints `filtros`, `ultima-carga`, `resumen`, `metricas?agrupar_por=`, `estudios`), `repository.py` (lee `dw` con la service role y pagina de a 1000, `:17-49`), `service.py` (suma, promedia y agrupa en Python; 11 agrupaciones en `GROUPINGS`, `:55-67`), `validate.py` (rango de fechas y dimensión válidos). Registrado en `main.py:22,58`. Trae todas las filas que cumplen el filtro en cada pedido y la pantalla hace varios pedidos por carga (`DashboardView.vue:74-89`).

**App Vue** (`tablero-vue/`): Vue 3 + Vite + `vue-echarts`; sin router ni store (una pantalla de ingreso y el tablero). Ingreso propio contra `/acceso/login` y `/acceso/verify-code`, con un `device_id` propio (`lib/session.ts:80`). Manda `allowed_roles` (`LoginView.vue:53`), y el backend responde 403 si el rol no figura (`acceso/service.py:224-225`). La sesión vive en `sessionStorage`. `VITE_API_URL` por defecto `http://localhost:8000` (`lib/api.ts:3`); puerto 5174 fijo (`vite.config.ts:7`).

## Por qué un warehouse y no un data lake

Los datos ya están en Postgres, son estructurados y las preguntas del gerente se repiten (cuántos, cuánto, cuánto tardan, por unas pocas dimensiones). Un esquema fijo con claves y tipos se valida más fácil que archivos crudos, y el análisis no compite con la base transaccional. Un lake sirve con fuentes heterogéneas o sin esquema, que no tenemos. **Es un argumento, no una decisión registrada**: el motivo del grupo está a confirmar.

## Por qué dos tableros

El operativo (React, `/tablero`) ya estaba (#129, #132), no necesita carga previa y muestra el estado de hoy. El de BI agrega cortes por dimensión y drill down sobre una copia analítica. Desventaja: dos pantallas que pueden dar números distintos si el warehouse está viejo. El motivo de tener los dos **está a confirmar con el grupo** (D-15).

## Seguridad

Solo gerente médico y administrador general, en tres capas: `allowed_roles` en el ingreso (evita mandar el código por mail a quien no entra), `require_role` en cada endpoint (la barrera real) y permisos del schema `dw`. El detalle devuelve nombres de pacientes (`service.py:161`): a decidir si corresponde. La plataforma React no manda `allowed_roles`, su login no cambia (`acceso/schemas.py:31`, valor por defecto `None`).

## Qué falta (para decirlo en el coloquio)

- Carga automática del warehouse (hoy a mano, sin worker ni cron) y carga incremental.
- `warehouse.sql` dentro de `schema.sql` y cubierto por `test_schema.py`.
- `tablero-vue/` en el CI y con despliegue (no hay `vercel.json` ni entrada en `render.yaml`).
- Comprobar con datos reales: conteo, idempotencia, claves, totales contra el tablero operativo, drill down, tema claro y pantalla angosta.

## Cómo defenderlo

1. Decir primero qué es: una copia analítica en estrella (grano: un estudio) y una pantalla aparte para la gerencia.
2. Mostrar `dw.v_study` y una tarjeta (por ejemplo "días de solicitud a resultado") y de dónde sale en el ETL (`warehouse.sql:197-199`).
3. Reconocer sin que pregunten: la carga es manual, no está en el CI ni en el despliegue y no se probó con datos reales. Está escrito como desvío D-15.
4. Si preguntan por Power BI: no hay archivos de Power BI en el repo; se usó Vue con ECharts.

Preguntas de práctica: `docs/estudio/10_preguntas_del_coloquio.md`, preguntas 47, 54 y 57 a 61.
