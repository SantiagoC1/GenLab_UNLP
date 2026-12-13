# Estado de pendientes P1 a P17 e issues

Revisado el 12/12/2026 contra `develop` (`252e1fa`). Los pendientes P1 a P17 vienen de `docs/Escenarios_laboratorio_genetica_v3.md` (sección "Pendientes y decisiones"); su tratamiento en la especificación está en `docs/Especificacion_requerimientos_GenLab.md`. "Resolución provisoria" significa que el sistema hace algo definido pero la decisión del PO o de la cátedra sigue abierta. Lo que el repo no permite afirmar figura como **a confirmar con el grupo**.

## P1 a P17

| P | Pendiente | Estado según el repo | Evidencia |
|---|---|---|---|
| P1 | Regla de correspondencia clínica con sospecha familiar sin síntomas | Resolución provisoria: la regla la resuelve el CDSS externo (D-9). El caso "sin síntomas" no está verificado: a confirmar | `backend/app/modules/consulta_medica/service.py:64-99` |
| P2 | Consecuencia de superar las cinco inasistencias | Abierto: al llegar a 5 solo avisa, no bloquea ni cobra (D-19) | `backend/app/modules/turnos/reglas.py:20`, caso TU-30 |
| P3 | Quién y cómo registra la inasistencia | Resolución provisoria: un administrativo, desde la pantalla de simuladores (D-6) | `backend/app/modules/turnos/router.py` |
| P4 | Estado al cancelar un turno | Resuelto por supuesto: vuelve a Pagado o Autorizado | `backend/app/modules/presupuesto_pago/estado.py:17` |
| P5 | Cómo se informa una VUS | Parcial: el informe clasifica variantes con "VUS" (`report.py`). Cómo se presenta al paciente: a confirmar | `backend/app/modules/bioinformatica/report.py:468` |
| P6 | Costo y estados del reanálisis | Parcial: el reanálisis es una solicitud aparte que no cambia el estado del estudio. No hay costo implementado: a confirmar | RPC `request_study_reanalysis`, `supabase/schema.sql:3920` |
| P7 | Cómo llega el volumen de la muestra y quién detecta el ADN insuficiente | Resolución provisoria: lo carga un administrativo y el volumen solo se registra, no decide; el bioinformático pide el remuestreo por ADN insuficiente | `backend/app/modules/turnos/reglas.py:21`, `presupuesto_pago/estado.py:26-29` |
| P8 | Pago particular tras un rechazo | Resolución provisoria: no se permite (D-10) | `backend/app/modules/presupuesto_pago/paciente.py` |
| P9 | Geolocalización del transportista | **No implementado** (M7-RF12 es [deseo]); la pantalla "Ubicación de una muestra" está oculta | `frontend/src/roles/pantallas.ts` (`oculta: true`) |
| P10 | Canal del chatbot | Resuelto de hecho: se arrancó por la plataforma (popup del paciente). WhatsApp no | `Especificacion_requerimientos_GenLab.md:378`; `frontend/src/components/ChatbotPopup.tsx` |
| P11 | Aprobación de las cuentas de autoalta | Resuelto: el administrador general aprueba o rechaza (`users.approved`) | `backend/app/modules/acceso/service.py`, `supabase/schema.sql:58` |
| P12 | Dispositivo nuevo y desbloqueo de cuentas | Resolución provisoria: código por mail según el dispositivo de confianza (D-8) y desbloqueo por el administrador general | `backend/app/modules/acceso/service.py:188-290` |
| P13 | Efecto de modificar síntomas de una patología sobre pacientes ya registrados | Resuelto: los síntomas del paciente son independientes de los de la patología | `supabase/schema.sql` (comentario sobre `patient_symptoms`, "P13") |
| P14 | Liquidación cuando la obra social cubre un porcentaje | **Abierto**: un estudio Autorizado se considera autorizado y pagado (M4-RF9) y el tablero ignora el porcentaje de cobertura | `docs/Tablero_gerencia.md`, sección "Lo que el tablero no puede decir" |
| P15 | Si los genes de hallazgos secundarios cuentan para la tarifa | Resolución provisoria: cuentan (D-11) | `backend/app/modules/presupuesto_pago/servicio.py`, `tarifa.py` |
| P16 | Cómo se organizan, leen y eliminan los avisos | Parcial: hay listado, contador de pendientes y lectura de un aviso; **no hay eliminación**: a confirmar | `backend/app/modules/avisos/router.py` |
| P17 | Contratación del módulo de optimización de recorridos | Parcial: el adaptador real existe (`OPTIMIZACION_RECORRIDO_URL`) y lo usa el worker de logística. El contrato con el grupo dueño: a confirmar | `backend/app/integrations/optimizacion_recorrido.py`, `backend/scripts/logistics_worker.py:73` |

## Issues

Todos figuran **abiertos** en GitHub (última actualización del 26/11/2026, sin comentarios), pero el código de la mayoría ya está en `develop`. La columna "Según el repo" dice si los criterios de aceptación del issue se cumplen; no cierra el issue.

| Issue | Título | Según el repo | Qué falta |
|---|---|---|---|
| #3 | [T3] Datos de ejemplo y recorrido de demostración | Cumplido en lo principal: `backend/scripts/seed.py` (con `make seed`), `docs/Recorrido_demo.md` y `docs/Casos_de_prueba_B.md`. El vocabulario del LEL no se verificó | Hecho en el #149: `feat/seed-namespace` (`--owner`, `--dry-run` y `SEED_DOCTOR_EMAIL`) ya está en `develop` y `Recorrido_demo.md` lo documenta; a confirmar el LEL |
| #5 | [T5] Casos de prueba de los módulos propios | Documento entregado (`docs/Casos_de_prueba_B.md`), con casos de Mercado Pago (MP), remuestreo (RE) y muestra sin umbral. No incluye casos de cuotas con estado (no implementadas, D-2) ni de historia clínica y auditoría (esos módulos tienen tests: `test_historia_clinica.py`, `test_auditoria.py`) | Casos manuales sin ejecutar; casos de historia clínica y auditoría, si el grupo los quiere en este documento |
| #19 | [4.3] Pagar de forma particular con registro financiero | Cumplido: M4-RF5 y M4-RF9 implementados y probados (`test_pago*.py`); además pago con Mercado Pago | Cerrar el issue (decisión del grupo) |
| #20 | [4.4] Aplicar un cupón de descuento | Cumplido: M4-RF6 (`test_pago_cupon.py`, casos CU-12 a CU-28) | Cerrar |
| #30 | [6.5] Recibir la notificación de la muestra | Cumplido con simulador (D-6): endpoint con sesión de administrativo; Telegram real no | Cerrar o reabrir con el alcance real (Telegram es [deseo]) |
| #91 | [N6] Cliente real de Cupones | Cumplido: `CuponesReal`, variables `CUPONES_URL`, `CUPONES_APIKEY` y `CUPONES_GERENTE_ID` en `Settings` y `.env.example`, mapeo de estados y tests con HTTP simulado (`test_cupones_real.py`) | Probar contra el servicio vivo (el issue estaba "bloqueado por datos del otro grupo") |
| #92 | [N7] Cliente real de Obras sociales | Cumplido: `ObrasSocialesReal`, variables en `Settings` y `.env.example`, tests (`test_obras_sociales_real.py`). La decisión 2 (quién registra la autorización) quedó como D-4: el registro manual y la consulta automática conviven | Probar en vivo; confirmar la decisión 2 con la cátedra |
| #93 | [N8] Factura con ARCA en homologación [deseo] | **No cumplido**: solo hay simulador (#146, `docs/ARCA_SIMULADO.md`) | Bloqueado por CUIT, certificado y punto de venta de homologación. Declarado en D-14 |

## Tablero de BI (#153): lo que no se comprobó

El informe del tablero no está en el repo: lo que sigue se verificó contra el código y lo que no se ejecutó figura como pendiente. Nada de esto se corrió contra la base de Supabase (regla de no tocarla).

| Qué | Estado | Dónde mirar |
|---|---|---|
| Conteo `studies` contra `fact_study` | **Sin comprobar contra datos reales.** `dw.refresh()` lo exige y aborta si no coinciden (`supabase/warehouse.sql:239-242`), pero nunca se ejecutó | `warehouse.sql` |
| Idempotencia de `dw.refresh()` | **Sin comprobar.** Leyendo el SQL: las dimensiones se actualizan con `on conflict` y los hechos se borran y recargan en una sola transacción (`:142-175`), así que repetirla con los mismos datos debería dar lo mismo. Las dimensiones nunca se podan (un paciente borrado de `public` queda en `dim_patient`) | `warehouse.sql` |
| Claves huérfanas | **Sin comprobar.** `dim_date` cubre 2024-01-01 a 2030-12-31 (`:36`): un estudio fuera de ese rango rompería la carga; un estado nuevo que no esté en `dim_state` también | `warehouse.sql` |
| Totales contra consultas directas | **Sin comprobar:** cotejar `/tablero-bi/resumen` con SQL sobre `public.*` y con `/tablero/caja` (el tablero operativo) | `tablero_bi/service.py:86` |
| Drill down (año, mes, día) | **Sin comprobar en el navegador.** Tiene pruebas de la lógica de rangos (`tablero-vue/src/lib/range.test.ts`) | `DashboardView.vue:129` |
| Tema claro y pantalla angosta | **Sin comprobar.** El tema inicial sigue la preferencia del sistema (`lib/theme.ts:11`); no hay prueba de diseño adaptable | `tablero-vue/src/style.css` |
| Carga automática del warehouse | **Abierto.** Se actualiza solo a mano; el tablero muestra la fecha de la última carga (`/tablero-bi/ultima-carga`) para que se note si está viejo | D-15 |
| `tablero-vue/` en el CI y en el despliegue | **Abierto.** `.github/workflows/ci.yml` solo tiene backend, chatbot y frontend; no hay `vercel.json` ni entrada en `render.yaml` | `docs/Despliegue.md`, sección 6 |
| `warehouse.sql` fuera de `schema.sql` | **Abierto.** La regla del equipo es reflejar el SQL en `schema.sql`; acá hay un archivo aparte que se ejecuta después. `test_schema.py` no lo mira | `supabase/` |
| Nombres de pacientes en el detalle | **A decidir.** `/tablero-bi/estudios` devuelve el nombre del paciente (`service.py:161`) a gerente y administrador general; no pasa por los permisos de historia clínica | `tablero_bi/service.py` |
| `.env.example` con una sola origen CORS | **Menor.** Quien copie la plantilla a `.env` pisa el valor por defecto del código y el tablero Vue local da error de CORS | `.env.example:20` |
| Pruebas locales del backend que dependen de variables del entorno | **Menor.** Se reprodujo la falla de 3 pruebas de Mercado Pago con variables exportadas (`docs/Checklist_release.md`) | `backend/tests/conftest.py` |

Preguntas abiertas con la cátedra (a confirmar con el grupo antes de preguntar):

- ¿Alcanza un warehouse con carga manual o esperan una carga programada?
- ¿Esperan Power BI (la rama se llamó `power-bi_vue`) o vale Vue con ECharts?
- ¿Se evalúan los dos tableros o hay que elegir uno para el coloquio?
- ¿Qué dimensiones y métricas son obligatorias? Hoy: fecha, paciente, médico, patología, obra social y estado, con 9 métricas.
- ¿El gerente puede ver nombres de pacientes o hay que anonimizar?
