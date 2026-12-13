# 05. Base de datos

## En 1 minuto

La base es **Postgres en Supabase**, una sola compartida por el grupo. Todo el esquema está en `supabase/schema.sql` (4529 líneas): se pega completo en el SQL Editor y se puede volver a ejecutar porque usa `if not exists` y `on conflict do nothing` (cabecera del archivo, líneas 1-3). El backend usa la **service role key**, que no pasa por RLS. Por eso RLS está activada en todas las tablas, sin políticas, y a los roles `anon` y `authenticated` se les quitan los permisos (`schema.sql:578-617`). La clave pública de Supabase no puede leer nada. Las contraseñas y los códigos por mail los maneja Supabase Auth (`auth.users`), no nosotros.

## Tablas principales (`supabase/schema.sql`)

| Grupo | Tablas | Línea |
|---|---|---|
| Acceso | `users`, `user_specialties`, `trusted_devices`, `specialties` | 35-74 |
| Configuración médica | `pathologies`, `symptoms`, `pathology_symptoms`, `app_settings` (estrategia del CDSS) | 92-135 |
| Pacientes | `patients`, `patient_pathologies`, `patient_symptoms`, `relatives`, `relative_symptoms`, `clinical_record_access` | 145-243 |
| Laboratorios y lotes | `extraction_labs`, `batches` | 245-270 |
| Estudios | `studies`, `study_pathologies`, `study_genes`, `study_state_history` | 280-320, 562 |
| Auditoría y avisos | `audit_log`, `notifications`, `notification_deliveries` | 334-356, 1084 |
| Dinero | `budgets`, `authorizations`, `coupons`, `payments`, `invoices` | 364-437 |
| Turnos y muestras | `appointments`, `samples`, `resamplings` | 448-492 |
| Logística | `daily_routes`, `route_stops`, `route_stop_samples` | 497-520, 659 |
| Bioinformática | `raw_data`, `analyses`, `variants`, `analysis_genes`, `reanalysis_requests` | 521-557, 3768-3781 |

Decisiones de modelado visibles en el archivo:

- Un paciente tiene identidad propia (DNI, nombre) y una cuenta de acceso (`patients.account_user_id`), que puede ser la de su madre o padre si es menor. Así dos hermanos comparten mail sin chocar con el mail único de Auth (comentario en `schema.sql:143-145`).
- Los estados (`studies.state`, `batches.state`, `authorizations.status`, `coupons.status`) son columnas de texto con `CHECK`. Cambiar valores es editar el `CHECK`, no migrar datos (cabecera, líneas 9-12).
- "Pompe urgente" es `studies.pompe_urgent` (booleano), no un estado.
- El resumen clínico (`patients.clinical_summary`) solo se lee desde el módulo de historia clínica, con permisos.

## RPC (funciones SQL) y triggers

Las RPC se llaman desde Python con `supabase_admin.rpc("nombre", {...})`. Las principales están listadas con su línea en `02_arquitectura.md`. Lo que hay que saber de cada familia:

- **Estado del estudio:** `change_study_state_atomic` (`schema.sql:1586`). Valida, actualiza y registra el historial en una transacción.
- **Logística:** `create_daily_route` (1245), `get_pending_samples` (1455), `register_route_pickup` (1729), `register_route_delivery` (2093). Usan `pg_advisory_xact_lock(74001, 1)` para que dos operaciones de logística no se pisen.
- **Lote y Ministerio:** `begin_batch_authorization` (4141), `authorize_batch_atomic` (4198), `fail_batch_authorization` (4310).
- **FedEx:** `begin_fedex_pickup_request` (2589), `complete_fedex_pickup_request` (2676), `fail_fedex_pickup_request` (2721), `confirm_fedex_collection` (2770). El retiro se registra en dos fases para no duplicar una reserva si la llamada a FedEx queda en duda (el backend define `FedexUncertainPickupError`, `integrations/fedex.py:20`).
- **Remuestreo y análisis:** `register_study_resampling_atomic` (3515), `attach_study_raw_data` (3264), `assign_study_analysis` (3160), `register_analysis_variant` (2972), `remove_analysis_variant` (3092), `complete_study_analysis` (3336), `request_study_reanalysis` (3920).
- **Avisos:** `register_notification_delivery_atomic` (4382).

Triggers declarados: `notification_deliveries_updated_at` (`schema.sql:1206`) y `record_completed_analysis_genes_trigger` (`schema.sql:3901`, guarda los genes cuando se completa un análisis).

Nota de mantenimiento: el archivo acumula migraciones por apéndice. Algunas funciones aparecen definidas más de una vez (`create_daily_route` en 697 y 1245, `register_study_resampling_atomic` en 2424 y 3515) y vale la última, porque `CREATE OR REPLACE` pisa a la anterior. A confirmar con el grupo si conviene consolidarlas.

## Auditoría

`audit_log` (`schema.sql:334`): entidad, id de la entidad, acción, quién, cuándo y un `details` en JSON. **No la llena un trigger** sino el backend: los servicios llaman a `record_audit` o `record_audit_safely` (`backend/app/modules/auditoria/service.py:8-47`) después de guardar el cambio. El motivo, según `docs/Informe_nuevos_requerimientos_GenLab.md` (requerimiento 7), es que el backend escribe con la service role y un trigger no sabría qué usuario hizo el cambio. `record_audit_safely` no deshace una operación ya hecha si falla la auditoría (por ejemplo un pago): lo registra en el log y sigue. Se llama desde `consulta_medica`, `familiograma`, `historia_clinica`, `presupuesto_pago` (varios archivos), `turnos` y `facturacion`. La lectura es solo para el administrador general (`auditoria/router.py:12`, `ADMIN_ONLY`). Lo que sí registra la base por sí misma es `study_state_history` (de qué estado a cuál, cuándo, quién).

## Login por código y dispositivos de confianza

Flujo implementado en `backend/app/modules/acceso/service.py`:

1. `login_user` (línea 195) busca la cuenta activa, valida mail y contraseña contra Supabase Auth (`sign_in_with_password`, línea 209) y suma un intento fallido si no coinciden (`_fail`, línea 174).
2. Si el navegador es de confianza, entra directo: el `device_id` que manda el frontend se guarda como hash SHA-256 (`_hash_device`, línea 188) y se consulta `repository.device_exists` (línea 214) en `trusted_devices`.
3. Si no, Supabase envía un código por mail (`sign_in_with_otp`, línea 219) y el backend devuelve un `challenge`, un token firmado de tipo `challenge` ligado al dispositivo (línea 229). Pedir otro código demasiado rápido da 429 (`TooManyRequests`, línea 225).
4. `verify_login_code` (línea 235) comprueba el `challenge`, valida el código con `verify_otp` (línea 254), reinicia `failed_attempts` y guarda el dispositivo como de confianza (`add_device`, línea 260).
5. **Bloqueo:** al llegar a `MAX_FAILED_ATTEMPTS` (5) la cuenta queda `blocked` (`service.py:180-183`). Solo el administrador general la desbloquea (`unblock_user`, línea 282, endpoint `POST /users/{user_id}/unblock`) o a mano con el SQL de la cabecera de `schema.sql`.

La tabla `trusted_devices` guarda `(user_id, device_hash)`, nunca el identificador del navegador (`schema.sql:74`, comentario).

Otras reglas de acceso en la base: un transportista por provincia (`users_one_carrier_per_province`) y `users.approved` para la aprobación de las autoaltas (`schema.sql:58`).

## El esquema `dw` (warehouse del tablero de BI)

Vive en `supabase/warehouse.sql`, **aparte de `schema.sql`**: se ejecuta después y se puede repetir (`create ... if not exists`, `on conflict`). Crea el esquema `dw` con un hecho (`fact_study`, una fila por estudio, `:86`), dimensiones (`dim_date`, `dim_patient`, `dim_doctor`, `dim_pathology`, `dim_insurer`, `dim_state`), una tabla puente `bridge_study_pathology` (un estudio puede tener varias patologías, `:118`), el registro de cargas `dw.load_log` (`:127`) y la vista `dw.v_study` (`:255`) que el backend lee. `dw.refresh()` (`:138`) actualiza las dimensiones y recarga los hechos completos; el esquema queda cerrado a `anon` y `authenticated` y solo lo usa la service role (`:304-311`). Para que el backend lo lea hay que agregar `dw` en Project Settings > API > Exposed schemas. No lo cubre `test_schema.py` y nada lo actualiza solo.

## Cómo probar el schema sin tocar la base compartida

`backend/tests/test_schema.py` verifica que el esquema coincida con `EstadoEstudio` y otras constantes del código. Para ejecutar el SQL de verdad hay que hacerlo en una base descartable (un proyecto de Supabase nuevo o un Postgres local con el esquema `auth` simulado). Ver `docs/Operacion_y_despliegue.md` (etapa 2). Nunca contra la base compartida.

## No verificado

- Si la base desplegada coincide con `schema.sql` (no se consultó Supabase por la regla de no tocarla).
- Si `warehouse.sql` se ejecuta sin errores y `dw.refresh()` es idempotente sobre datos reales: se leyó el SQL, no se corrió.
- Líneas de tablas dentro de los rangos de la primera columna: son el inicio y el final aproximado de cada bloque de `create table`.
