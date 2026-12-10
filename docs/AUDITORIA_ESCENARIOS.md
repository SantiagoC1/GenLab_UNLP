# Auditoría de cumplimiento de los escenarios (Leite, v3)

**Fecha:** 2026-12-09 · **Rama:** `docs/audit-escenarios` (desde `develop`, `d1dc941`) · **Alcance:** solo lectura del código; lo único escrito es este informe.
**Fuente:** `docs/Escenarios_laboratorio_genetica_v3.md`.

> **Nota sobre el número de escenarios.** El documento tiene **43** escenarios, no 41. Los 42 (historial de estados) y 43 (auditoría) son los escenarios nuevos de la cátedra. Se auditaron los 43.

## Convenciones

- **CUMPLE:** hay evidencia de código (archivo:línea) para todos los episodios y excepciones.
- **PARCIAL:** falta al menos un episodio o una excepción, o se cumple solo con una integración simulada o con una acción manual que el escenario no prevé.
- **NO CUMPLE:** el comportamiento no existe.
- **DESVÍO DECLARADO:** el sistema hace algo distinto del escenario y la diferencia está declarada (en la especificación, en el código o en el pedido de esta auditoría).
- **NO APLICA:** [deseo] o pendiente Pn sin decisión.
- Las rutas son relativas a `backend/app/` (BE) o a `frontend/src/` (FE). `schema.sql` es `supabase/schema.sql`.
- Sin evidencia no se marca CUMPLE. Los episodios que dependen de un actor externo (la obra social, FedEx, el Ministerio, Corea) se evalúan por lo que hace la plataforma.

---

## a) Resumen

| Calificación | Cantidad | Escenarios |
|---|---|---|
| CUMPLE | 29 | 1, 2, 3, 5, 6, 7, 10, 11, 12, 14, 15, 16, 17, 18, 19, 21, 25, 26, 27, 28, 31, 35, 37, 38, 39, 40, 41, 42, 43 |
| PARCIAL | 10 | 4, 8, 9, 22, 23, 24, 29, 30, 34, 36 |
| NO CUMPLE (escenario completo) | 0 | — |
| DESVÍO DECLARADO | 3 | 13, 20, 32 |
| NO APLICA | 1 | 33 |

Dentro de los PARCIAL hay **episodios sueltos que sí son NO CUMPLE** (por ejemplo el episodio 5 del escenario 30, la alerta de lote urgente). Están en la sección c.

### Resultado de los tests (sin arreglar nada)

| Suite | Resultado |
|---|---|
| Backend `pytest` (con `.venv`) | **2098 pasaron, 0 fallaron** (52 s). `ruff check` y `ruff format --check` sin observaciones. |
| Frontend `vitest run` | **767 pasaron, 6 fallaron** de 773. |

- Los 4 de `carrier/` (3 de `DailyRoutePage`, 1 de `RetiroDeMuestrasPantalla`) fallan por el formato de fecha del locale en Windows (`3/12/26, 11:00:00 a. m.`). Ya estaban identificados.
- Los otros 2 (`PresupuestosPantalla` y `inicio.test.tsx`, "shows the next step…") fallaron por timeout bajo la carga de la corrida completa. Corridos solos pasan (12 de 12). Son tests intermitentes y no un fallo de comportamiento.
- Con el `python` global el backend ni siquiera importa: falta `reportlab`. Hay que usar `backend/.venv`.

### Hallazgos graves

1. **El cierre y el retiro de lotes (29, 30, 31, 32) dependen de pasos manuales e integraciones simuladas o solo reales.**
   - El permiso del Ministerio es una función fija que duerme 5 s y siempre devuelve un permiso (`modules/logistics/ministry.py:138-155`).
   - Se dispara con un botón del administrativo (`modules/logistics/router.py:173-187`), no solo al cerrarse el lote. El adaptador `integrations/ministerio_salud.py` no lo usa nadie y su versión real lanza `NotImplementedError` (`:32`).
   - Programar y refrescar FedEx **solo funciona con `INTEGRACION_FEDEX=real`**. En modo simulador responde 503 (`modules/logistics/service.py:559-564`).
   - **No existe alerta al administrativo cuando se cierra un lote urgente** (episodio 5 del escenario 30).
2. **La inasistencia (23) y la notificación de la muestra (24) no son automáticas.**
   - Ambas las ejecuta un administrativo (`modules/turnos/router.py:153`, `:159-171`), con la pantalla "Simuladores".
   - Nada marca como ausente un turno vencido. Si nadie lo registra, el paciente no puede reprogramar, y cancelar un turno vencido se rechaza (`modules/turnos/servicio.py:188-193`).
3. **El archivo `.env.example`, que está versionado, contiene usuario y contraseña de FedEx que parecen reales** (líneas 43-44). No se transcriben acá. Conviene rotarlas y dejar el ejemplo con valores vacíos.
4. **El feriado se calcula con una lista de 2026 solamente** (`modules/turnos/reglas.py`, constante `FERIADOS`). Desde el 1/1/2027 no habrá feriados: se ofrecerán turnos, órdenes del día y retiros FedEx en días no hábiles.
5. **La regla del tamaño del lote (10) y del cierre por Pompe urgente vive solo en una función SQL** (`schema.sql:2092`, `:2298`, `:2335`) y **no tiene ningún test automático**. Los tests de logística usan mocks.
6. **Dos funciones SQL que el backend llama no están en el repositorio**: `attach_study_raw_data` (`modules/bioinformatica/repository.py:152`, escenario 34) y `complete_study_analysis` (`:262`, escenario 36). No figuran en `supabase/schema.sql` ni en ningún otro archivo versionado. Los tests pasan porque usan repositorios simulados. Si no están aplicadas en la base compartida, cargar datos crudos y finalizar un análisis fallan. No se consultó la base (no se debe tocar), así que **debe verificarse a mano**; por eso 34 y 36 quedan PARCIAL.
7. **La regla de correspondencia clínica (9) se delega al CDSS.** El simulador devuelve `["FABRY"]` ante cualquier síntoma (`integrations/cdss.py:41-42`), así que la regla "síntoma cardinal o 2 secundarios" no se evalúa localmente.
8. **La documentación quedó desactualizada respecto del código**: la especificación sigue pidiendo mapa (M6-RF1), y el informe de nuevos requerimientos todavía habla del umbral de 2 ml que ya no existe.

---

## Verificación de las reglas numéricas y de estado

| Regla | Resultado | Evidencia |
|---|---|---|
| Tarifa 500 USD hasta 5 genes + 30 USD por gen adicional | **CUMPLE** | `modules/presupuesto_pago/tarifa.py:3-5`, `:8-14`. Se calcula con `len(estudio.genes)` (`servicio.py:50-65`): los genes de hallazgos secundarios **sí** cuentan (P15, sin decisión). El paciente no edita el importe. |
| Turnos de 15 min, lunes a viernes, de 9 a 18, sin feriados | **CUMPLE** (con la salvedad de la lista de feriados de 2026) | `modules/turnos/reglas.py:13-15`; `turnos_del_dia`; `modules/turnos/servicio.py:582-594`. |
| Volumen mínimo de 2 ml | **NO EXISTE (y el v3 lo descarta)** | El escenario 24 dice que no hay mínimo. Se valida solo `0 < ml ≤ 50` (`modules/turnos/schemas.py:92`) y toda muestra pasa a Listo para retirar (`servicio.py:294-329`). Tus pruebas MU-02 y MU-04 (`docs/Casos_de_prueba_B.md:209-211`) son coherentes. `docs/Informe_nuevos_requerimientos_GenLab.md:36` todavía cita `VOLUMEN_MINIMO_ML = 2.0`: está desactualizado. |
| Lote de 10 | **CUMPLE** (sin test) | `schema.sql:2092` (`v_batch_capacity := 10`), `:2298`, `:2347-2359`. Hay un único lote abierto (`schema.sql:272-273`). |
| Cierre anticipado por Pompe urgente (< 4 meses) | **CUMPLE** (sin test del lote) | La marca se calcula en `modules/consulta_medica/service.py:25` (`POMPE_URGENT_MONTHS = 4`), `:221-234`, `:315`. El cierre está en `schema.sql:2334-2346`. |
| Límite de 5 inasistencias | **CUMPLE** (informa, no bloquea, como pide el escenario) | `modules/turnos/reglas.py:17`; `modules/turnos/servicio.py:246-292`. |
| Bloqueo tras 5 intentos fallidos | **CUMPLE** | `core/config.py:16`; `modules/acceso/service.py:174-185` (`_fail`). Desbloqueo por el administrador general: `:282-290` (P12). También cuenta el código por mail incorrecto (`:258`). |
| Un transportista por provincia | **CUMPLE** | Índice único `schema.sql:62-64`; validación `modules/acceso/validate.py:92-99`; carrera manejada en `modules/acceso/service.py:111`. |
| Retiros FedEx de 9 a 18, días hábiles | **CUMPLE** (el límite de las 18:00 es inclusivo) | `modules/logistics/service.py:449-493`; el horario está en `:479` (`<= time(18, 0)`): admite un retiro a las **18:00 en punto**. El escenario dice "de 9 a 18". Conviene decidir si 18:00 es válido. |
| Vuelta de estado al cancelar el turno | **CUMPLE** | `modules/turnos/servicio.py:176-226` (`_estado_previo_al_turno`); transiciones en `modules/presupuesto_pago/estado.py:17-19`. Test: `backend/tests/test_turnos_cancelacion.py`. |

### Catálogo de estados vs. estados reales

- Los 12 estados del catálogo coinciden con `EstadoEstudio` (`core/enums.py:10-21`). Pompe urgente es una marca aparte, como dice el catálogo (`:7`).
- BE y base de datos: `backend/tests/test_schema.py:41` verifica que los estados de las tablas coincidan con el enum.
- FE: `components/ui/status.ts` (mapa de estados) tiene los 12.
- Los retrocesos están todos: cancelación `TurnoSacado → Pagado/Autorizado`; inasistencia, `TurnoSacado → TurnoSacado`; remuestreo, `EnViajeACorea / EnElAreaDeBioinformatica / EnAnalisisPorUnBioinformatico → TurnoSacado` (`estado.py:20-35`); rechazo, `Rechazado → Autorizado`.
- Falta, a propósito, `Rechazado → Pagado` (P8 sin decisión): tras un rechazo no hay pago particular (`modules/presupuesto_pago/paciente.py:531-537`).
- El estado de reanálisis no existe (P6): `ResultadoDisponible` no tiene salidas (`estado.py:36`) y el reanálisis se registra aparte (`modules/bioinformatica/service.py:1406-1470`).

### Permisos por rol

Cada ruta del frontend se limita al rol propio (`App.tsx`, `authorizedScreens` por `rol`) y cada router del backend usa `require_role`. No encontré un endpoint que deje hacer algo a un rol que el escenario no autoriza, con estas salvedades:

- **Cualquier médico tratante puede leer y guardar los familiares de cualquier paciente** (`modules/familiograma/router.py:26-45`, `DOCTOR_ONLY` sin comprobar de quién es el paciente), y buscar a cualquier paciente por DNI (`modules/consulta_medica/router.py:59-63`). Esto último es lo que pide el escenario 9. Lo primero no. No hay vínculo médico–paciente en el modelo para restringirlo, salvo la historia clínica, que sí tiene control de acceso (`modules/historia_clinica/router.py:29-49`).
- **Cualquier médico puede dar de alta un estudio para cualquier paciente** (`consulta_medica/service.py:290-300`).
- **El mensaje de cuenta bloqueada o pendiente se devuelve antes de validar la contraseña** (`modules/acceso/service.py:155-171`). Quien conoce un mail sabe si la cuenta existe y si está bloqueada o pendiente.
- Bien resuelto: el historial de estados responde 404 si el usuario no tiene permiso (`consulta_medica/service.py:349-358`, `:404-410`). Los avisos son solo del dueño (`modules/avisos/router.py:78-100`). El PDF del cupón lo ve el gerente, el médico que lo tiene o el paciente que lo recibió (`modules/cupones/router.py:161-171`).
- El tablero lo ven el gerente médico **y el administrador general** (`modules/tablero/router.py:27`). Los escenarios no lo definen (no hay escenario de tablero); es un [supuesto].

---

## b) Tabla de los 43 escenarios

| # | Escenario | Rol | Calificación | Evidencia | Observación |
|---|---|---|---|---|---|
| 1 | Registrarse por autoalta | Médico, administrativo, bioinformático, gerente | **CUMPLE** | BE `modules/acceso/router.py:44-50`; `catalogs.py:32-37`; `service.py:115-122`, `:306-323`, `:167-170`; FE `roles/publico/RegistroPantalla.tsx`; test `tests/test_access.py` | Confirma #127 y P11: la cuenta nace `approved=false`, no ingresa hasta que la aprueba el administrador general, y rechazar borra la cuenta y libera el mail. El transportista no está en la autoalta. |
| 2 | Dar de alta a un usuario | Administrador general | **CUMPLE** | `modules/acceso/service.py:125-152`; `validate.py:92-99`; `schema.sql:62-64`; FE `roles/administrador_general/AltaUsuarioPantalla.tsx` | Credenciales por mail; si el mail falla, el alta se deshace (`:140-150`). Un transportista por provincia. |
| 3 | Activar la cuenta del paciente | Paciente | **CUMPLE** | FE `App.tsx:29` (redirige a cambiar contraseña); BE `modules/acceso/service.py:264-279`; FE `components/ChangePasswordForm.tsx` | Para el menor, las credenciales van al mail del padre o la madre (`consulta_medica/service.py:102-123`). |
| 4 | Ingresar al sistema | Todos | **PARCIAL** | `modules/acceso/service.py:195-261`; `core/config.py:16`; FE `roles/publico/IngresarPantalla.tsx`, `lib/access.ts:67-79` | Confirma tu sospecha: el código por mail ([deseo]) **sí existe**, vía OTP de Supabase y con vencimiento a los 10 minutos. Pero solo reconoce el **dispositivo** (hash de un `device_id`). **No evalúa la red / IP**, que el escenario nombra (P12). Bloqueo a los 5 intentos y desbloqueo por el administrador: cumplen. |
| 5 | Dar de alta una patología | Gerente médico | **CUMPLE** | `modules/config_medica/router.py:49-55`; `service.py:41`; FE `roles/gerente_medico/PatologiasPantalla.tsx` | Duplicado rechazado (`service.py:41`). Los genes los mantiene Apigen (`router.py:43`). |
| 6 | Modificar síntomas de una patología | Gerente médico | **CUMPLE** | `modules/config_medica/router.py:70-76` | El cambio rige hacia adelante: los síntomas del paciente se guardan en `patient_symptoms`, aparte (P13). |
| 7 | Registrar síntomas con SNOMED | Médico, gerente | **CUMPLE** | `modules/consulta_medica/validate.py:8`, `:45-58` (mínimo 3 letras); `router.py:47-56`; `:80-88` (símbolos válidos, sin texto libre) | SNOMED en modo simulador por defecto (`core/config.py:48`). |
| 8 | Construir el familiograma | Médico | **PARCIAL** | `modules/familiograma/service.py:187-202`; FE `roles/medico_tratante/FamiliogramaPantalla.tsx:238` | El módulo devuelve **SVG**, no PDF, y "no se guarda la imagen: se genera cada vez" (`service.py:188-193`). El escenario pide el PDF **asociado al paciente**. Si el módulo cae, devuelve 503 y los familiares se conservan: cumple. |
| 9 | Dar de alta al paciente | Médico | **PARCIAL** | `modules/consulta_medica/service.py:78-99`, `:156-218`; `validate.py:112-123`; FE `roles/medico_tratante/AltaPacientePantalla.tsx:33` | DNI existente → presenta al paciente (FE `:33`) y se sigue con el estudio. La sospecha familiar sin síntomas está permitida (P1). **La regla de correspondencia se delega al CDSS** y, en simulador, no equivale a la regla "cardinal o 2 secundarios". El dictado por micrófono [deseo] no existe (NO APLICA). |
| 10 | Dar de alta el estudio | Médico | **CUMPLE** | `modules/consulta_medica/service.py:237-318` | Genes de Apigen + manuales (`:290-310`); estado Creado; Pompe urgente si hay Pompe y < 4 meses (`:228-234`, `:315`); Apigen caído → no se crea (`:253`). P15: los genes secundarios cuentan para la tarifa. |
| 11 | Emitir el presupuesto | Administrativo | **CUMPLE** | `modules/presupuesto_pago/router.py:149-168`; `servicio.py:40-100`; `tarifa.py` | Bandeja de Creado sin presupuesto; tarifa fija; aviso al paciente. |
| 12 | Elegir cobertura por obra social | Paciente | **CUMPLE** | `modules/presupuesto_pago/paciente.py:181-246` | Obra social no listada → solo pago particular (`:211`). El estudio sigue en Creado. P14 (diferencia a cargo) sin resolver. |
| 13 | Pagar de forma particular | Paciente | **DESVÍO DECLARADO** | `modules/presupuesto_pago/paciente.py:47-50`, `:247-300`; `mercadopago.py:51`, `:100`, `:181-195`; `core/config.py:71`, `:75-80` | Confirmado. Con `INTEGRACION_MERCADOPAGO=simulador` el pago es simulado y se asienta; con `real` se paga en Mercado Pago, con **hasta 6 cuotas** (`mercadopago_max_installments`). La especificación lo declara fuera de alcance (`docs/Especificacion_requerimientos_GenLab.md:425`). Las cuotas no figuran en ningún escenario. |
| 14 | Aplicar un cupón | Paciente | **CUMPLE** | `modules/presupuesto_pago/paciente.py:340-400`, `:494-506`, `:323-338` | PDF o código; vigencia consultada al módulo; el uso se informa al pagar. |
| 15 | Generar cupones | Gerente médico | **CUMPLE** | `modules/cupones/router.py:93-100`; `servicio.py` | Error del módulo → no se muestran cupones. |
| 16 | Asignar cupones al médico | Gerente médico | **CUMPLE** | `modules/cupones/router.py:116-124`; `servicio.py:93-125` | Aviso al médico (`:125`). Solo un médico tratante registrado. |
| 17 | Asignar un cupón al paciente | Médico | **CUMPLE** | `modules/cupones/router.py:141-150`; `servicio.py:157-167` | Sin cupones disponibles → error `sin_cupones`. |
| 18 | Registrar la autorización de la obra social | Administrativo | **CUMPLE** | `modules/presupuesto_pago/router.py:304-331`; `autorizacion.py:64-136` | Registro manual de "Autorizado" o "Rechazado" con motivo; aviso al paciente. **Extra no pedido:** hay una consulta automática al módulo de obras sociales (`actualizar-estado`, `router.py:325-331`) que el escenario excluye (restricción: "no hay consulta automática"). |
| 19 | Reautorización con demanda | Paciente, administrativo | **CUMPLE** | `modules/presupuesto_pago/paciente.py:388-475`; `router.py:334-350` | PDF validado por contenido (`:389-400`), aviso al administrativo (`:440-475`). |
| 20 | Sacar turno de extracción | Paciente | **DESVÍO DECLARADO** | FE `roles/paciente/TurnoPantalla.tsx:116`, `:253-305`; BE `modules/turnos/servicio.py:110-174` | Confirmado: no hay mapa (no hay librería de mapas en `frontend/package.json`); son tarjetas con filtro por provincia y un buscador por nombre. La especificación (M6-RF1, `Especificacion_requerimientos_GenLab.md:221`) y `Casos_de_prueba_B.md:170` siguen diciendo mapa. Turnero, ocupado antes de reservar y estado: cumplen. |
| 21 | Descargar orden y consentimiento | Paciente | **CUMPLE** | `modules/turnos/documentos.py`; `router.py` (documentos); FE `roles/paciente/DocumentosPantalla.tsx:31`, `:83` | |
| 22 | Cancelar el turno | Paciente | **PARCIAL** | `modules/turnos/servicio.py:176-226` | Cancelar libera el turno, anula el recordatorio y devuelve el estado: cumple. **Falla la excepción**: con el turno vencido el sistema responde error 409 ("lo registra el laboratorio como inasistencia", `:188-193`) y no lo trata él mismo como inasistencia. |
| 23 | Registrar inasistencia y reprogramar | Sistema, paciente | **PARCIAL** | `modules/turnos/servicio.py:246-292`; `router.py:153-156`; FE `roles/administrativo_laboratorio/simuladores/LaboratorioExtraccionSimulador.tsx` | Confirma P2/P3: quien registra la inasistencia es un **administrativo** (`require_role(ADMINISTRATIVO)`), desde la pantalla "Simuladores". Contador, aviso con la cantidad, nueva reserva y el informe al llegar a 5 funcionan. **No hay proceso que detecte solo los turnos vencidos**: el episodio 1 dice "el sistema registra". P2 sin decisión: a las 5 solo se informa (`:274`), no hay bloqueo ni pérdida, igual que el escenario. |
| 24 | Tomar y notificar la muestra | Paciente, laboratorio, sistema | **PARCIAL** | `modules/turnos/router.py:159-171`; `servicio.py:294-329`; `schemas.py:92` | Confirma tu duda: la notificación **la hace un administrativo** con su sesión (el propio código lo dice, `router.py:167-169`), a la espera de decidir el canal (P7). El escenario pide que el sistema la reciba "sin intervención de personas". El bot de Telegram [deseo] no existe (NO APLICA). Volumen: solo se registra, sin mínimo: cumple. |
| 25 | Solicitar el remuestreo | Administrativo, bioinformático | **CUMPLE** | `modules/turnos/servicio.py:331-470`; `estado.py:30-35`; `schema.sql:2494`, `:3437`; `lib/remuestreo.ts`; FE `roles/administrativo_laboratorio/RemuestreoPantalla.tsx` | Motivo, aviso a médico y paciente, el estudio sale del lote, vuelve a Turno sacado, sin nuevo cobro. Test: `tests/test_turnos_remuestreo.py` (32 tests). |
| 26 | Generar y consultar la orden del día | Sistema, transportista | **CUMPLE** | `modules/logistics/generation.py:16-17`, `:95-130`; `scheduler.py`; `scripts/logistics_worker.py`; FE `roles/carrier/DailyRoutePage.tsx:127` | Sin recorrido en fines de semana y feriados; mensaje si no hay muestras. **La generación la hace un proceso aparte (`scripts/logistics_worker.py`)**, que tiene que estar corriendo. El optimizador de recorridos es un simulador (P17); la versión real existe pero no está confirmada. App del transportista [deseo]: solo web. |
| 27 | Retirar muestras en un laboratorio | Transportista | **CUMPLE** | `schema.sql:1703-2021` (en particular `:1801`, "Previous collection stops are pending"); `modules/logistics/router.py:57-75`; FE `roles/carrier/RetiroDeMuestrasPantalla.tsx` | Paradas en orden, estado En camino, parada completada. |
| 28 | Entregar las muestras y armar el lote | Transportista, sistema | **CUMPLE** | `schema.sql:2067-2375` (en especial `:2092`, `:2231`, `:2274-2300`, `:2311`); FE `roles/carrier/EntregaDeMuestrasPantalla.tsx` | Lote de 10 por orden de llegada, queda abierto aunque termine el día (índice único `:272-273`), un lote nuevo se abre cuando hace falta. **Sin test automático de la regla** (es SQL; los tests usan mocks). |
| 29 | Solicitar permiso del Ministerio | Sistema, API | **PARCIAL** | `modules/logistics/service.py:796-1000`; `ministry.py:138-155`; `router.py:173-187`; `integrations/ministerio_salud.py:32` | Confirma que es un stub. (1) Un administrativo lo dispara a mano, no el sistema al cerrar el lote. (2) La función simulada duerme 5 s y **siempre otorga** el permiso. (3) El adaptador real lanza `NotImplementedError` y no se usa. CSV y PDF se generan y se asocian al lote: cumple. Sin permiso no se puede programar el retiro: cumple por el estado (Cerrado ≠ Autorizado). |
| 30 | Cerrar un lote por Pompe urgente | Sistema | **PARCIAL** | `schema.sql:2334-2346`; FE `roles/administrativo_laboratorio/LotesPantalla.tsx:260`, `:304-310` | Cierre anticipado y lote siguiente: cumplen. **Falta el episodio 5**: no hay aviso ni alerta al administrativo para programar el retiro; solo una nota informativa en la pantalla de lotes. El permiso del Ministerio sigue las limitaciones del escenario 29. |
| 31 | Programar el retiro con FedEx | Administrativo | **CUMPLE** | `modules/logistics/service.py:449-493`, `:536-626`; `integrations/fedex.py:266-272`; FE `roles/administrativo_laboratorio/RetiroFedexPantalla.tsx` | Valida día hábil, 9 a 18 y precisión de minutos; maneja "no confirmó". **Solo con `INTEGRACION_FEDEX=real`**; en modo simulador responde 503 (`service.py:559-564`). El 18:00 en punto es válido. |
| 32 | Registrar el retiro por FedEx | FedEx, sistema | **DESVÍO DECLARADO** | `modules/logistics/service.py:628-688`; `router.py:159-172`; `docs/Especificacion_requerimientos_GenLab.md:63` | El escenario pide que FedEx llame a la URL del lote. **No hay endpoint de entrada**: el administrativo "refresca" y el sistema consulta a FedEx; si responde RETIRADO se confirma. El cambio de estado de lote y estudios se hace con una función SQL (`confirm_fedex_collection`, `repository.py:370`). La especificación lo deja como pregunta abierta (`:63`). Hoy requiere acción manual para enterarse. |
| 33 | Consultar la ubicación de una muestra | Administrativo | **NO APLICA** | FE `roles/administrativo_laboratorio/UbicacionMuestraPantalla.tsx:1-10` | [deseo] sin integración (P9). Es una pantalla vacía (`PantallaVacia`) **que aparece en el menú**. |
| 34 | Cargar los datos crudos | Administrativo | **PARCIAL** | `modules/bioinformatica/service.py:194-262`; `repository.py:145-158`; FE `roles/administrativo_laboratorio/DatosCrudosPantalla.tsx` | Archivo vacío rechazado (`:213-214`); aviso a los bioinformáticos (`:242`). El cambio de estado y la disolución del lote los haría la función SQL `attach_study_raw_data`, **que no está versionada** (ver hallazgo 6): sin ella no hay evidencia de esos episodios. |
| 35 | Tomar un estudio | Bioinformático | **CUMPLE** | `modules/bioinformatica/repository.py:42-49` (Pompe primero, luego por llegada); `service.py:286-309`; FE `roles/bioinformatico/EstudiosDisponiblesPantalla.tsx` | Si otro lo tomó, devuelve `analysis_already_assigned`. |
| 36 | Registrar variantes y finalizar | Bioinformático, sistema | **PARCIAL** | `modules/bioinformatica/service.py:835-1005`, `:1171-1250`, `:780`, `:987`; `repository.py:262`; FE `roles/bioinformatico/AnalisisPantalla.tsx` | Clasificación desde Apigen (no editable); negativo si no hay variantes; ADN insuficiente → remuestreo (esa sí está versionada: `register_study_resampling_atomic`); PDF y aviso a médico y paciente. Finalizar el análisis llama a `complete_study_analysis`, **no versionada** (hallazgo 6). P5 (VUS) sin decisión. |
| 37 | Consultar el resultado | Médico | **CUMPLE** | `modules/bioinformatica/service.py:1063-1085`, `:1147-1157`; FE `roles/medico_tratante/ResultadoPantalla.tsx` | |
| 38 | Descargar el resultado | Paciente | **CUMPLE** | `modules/bioinformatica/service.py:1086-1112`, `:1159-1169`; FE `roles/paciente/ResultadoPantalla.tsx` | |
| 39 | Solicitar el reanálisis | Médico | **CUMPLE** | `modules/bioinformatica/service.py:1252-1470`; FE `roles/medico_tratante/ReanalisisPantalla.tsx`; test `tests/test_bioinformatics_reanalysis.py` | Muestra genes pendientes; si no hay nuevos, rechaza. Reusa los datos crudos. P6 (costo y estados) sin decisión. |
| 40 | Consultar al chatbot | Paciente | **CUMPLE** | `modules/chatbot/router.py:15-26`; `integrations/chatbot.py:41-79`; FE `components/ChatbotPopup.tsx`, `components/Layout.tsx:398` | Solo el paciente; canal: popup dentro de la plataforma (P10, resuelto de hecho). Si el chatbot no responde → `InvalidIntegration` (503) y el popup muestra el error con reintento. Por defecto corre el simulador (`chatbot_integration`). |
| 41 | Consultar avisos pendientes | Todos | **CUMPLE** | `modules/avisos/router.py:38-100`; `integrations/avisos.py:65-71`; FE `roles/comun/AvisosPantalla.tsx:167-168`; `components/Layout.tsx:138-145` | Solo por mail y dentro del sistema (el canal "sms" lanza error, `avisos.py:65-71`); lista vacía; insignia de pendientes. |
| 42 | Historial de estados | Médico, paciente, administrativo | **CUMPLE** | `modules/consulta_medica/service.py:349-371`, `:404-410`; `tests/test_study_history.py` | Fecha, quién (nulo si lo cambió una señal externa), duración desde el estado anterior; 404 sin permiso. |
| 43 | Consultar la auditoría | Administrador general | **CUMPLE** | `modules/auditoria/router.py:12-15`; `lib/audit.ts`; FE `roles/administrador_general/AuditoriaPantalla.tsx` | Filtra por tipo, lista vacía. Audita también estudios y lotes. |

---

## c) Detalle de PARCIAL y NO CUMPLE

Esfuerzo: **S** = menos de un día · **M** = 1 a 3 días · **L** = más de 3 días o depende de terceros.

### Escenario 4 · Ingresar al sistema · PARCIAL
- **Qué falta:** reconocer una **red** nueva (el escenario habla de "dispositivo o red"). Hoy solo se compara un hash del `device_id` guardado en el navegador (`modules/acceso/service.py:188-193`, `:206-209`). Una persona que cambie de red con el mismo navegador no recibe el código, y quien cambie de navegador recibe uno aunque sea la misma red.
- **Decisión pendiente:** es P12. Si el equipo decide que "dispositivo" alcanza, se pasa a CUMPLE sin tocar código y solo se documenta.
- **Esfuerzo:** S si se documenta; M si se agrega la IP (hay que decidir cómo leerla detrás del proxy).

### Escenario 8 · Construir el familiograma · PARCIAL
- **Qué falta:** el episodio 5 dice que el sistema "recibe el familiograma en PDF y lo asocia al paciente". El módulo devuelve **SVG** (`integrations/familiograma.py`, `generar_familiograma`), la pantalla lo muestra como imagen (`FamiliogramaPantalla.tsx:238`) y **no se guarda ni se descarga** (`modules/familiograma/service.py:188-193`).
- **Esfuerzo:** M (convertir a PDF con `reportlab` en el backend y guardarlo en el paciente, o declarar el desvío).

### Escenario 9 · Dar de alta al paciente · PARCIAL
- **Qué falta:** la regla "síntoma cardinal o dos secundarios" no la evalúa el sistema: se pregunta al **CDSS** (`modules/consulta_medica/service.py:64-99`). El simulador responde `["FABRY"]` ante cualquier síntoma (`integrations/cdss.py:41-42`): con el simulador, una sospecha clínica de Fabry siempre pasa y la de cualquier otra patología siempre se bloquea. Con la versión real, la regla depende de la estrategia que elija el gerente (`config_medica/router.py:57-66`).
- **El dictado por micrófono** [deseo] no existe (no hay `SpeechRecognition` en el frontend). Es NO APLICA.
- **Esfuerzo:** S si se documenta como delegación al CDSS; M si se agrega la evaluación local como respaldo.

### Escenarios 34 y 36 · Datos crudos y finalización del análisis · PARCIAL
- **Qué falta:** versionar en `supabase/schema.sql` las funciones `attach_study_raw_data` (`modules/bioinformatica/repository.py:152`) y `complete_study_analysis` (`:262`), o confirmar que están aplicadas en la base compartida. Hoy el repositorio no puede recrear una base que funcione para estos dos escenarios.
- **Esfuerzo:** S si ya existen en la base (solo copiar la definición al esquema); M si hay que escribirlas (cambio de estado a En el área de bioinformática, disolución del lote, cierre del análisis, resultado).

### Escenario 22 · Cancelar el turno · PARCIAL
- **Qué falta:** la excepción "si la hora ya pasó, se trata como inasistencia". Hoy el sistema solo rechaza (`modules/turnos/servicio.py:188-193`, `code="turno_pasado"`) y el estudio queda con un turno vencido "Programado" hasta que un administrativo lo registre como ausente. Mientras tanto, el paciente no puede sacar otro (`:110-120`, `ya_tiene_turno`).
- **Esfuerzo:** S si la cancelación vencida llama a `registrar_inasistencia`. Depende de P3 (quién registra), ver escenario 23.

### Escenario 23 · Registrar inasistencia · PARCIAL
- **Qué falta:** el episodio 1 dice que "el sistema registra la inasistencia". Hoy es un endpoint que usa un administrativo (`modules/turnos/router.py:153-156`) desde la pantalla "Simuladores"; **ningún proceso programado revisa los turnos vencidos**. El único worker de turnos (`scripts/reminder_worker.py`) manda recordatorios.
- **Cumple:** contador, aviso con la cantidad acumulada, nueva reserva con el estudio en Turno sacado, aviso al llegar a 5 sin bloqueo (`servicio.py:246-292`).
- **Decisión pendiente:** P3 (quién y cómo) y P2 (consecuencia a las 5). El código es coherente con lo que el escenario deja abierto.
- **Esfuerzo:** M (proceso que marque como ausentes los turnos vencidos sin muestra) una vez resuelto P3.

### Escenario 24 · Tomar y notificar la muestra · PARCIAL
- **Qué falta:** "el sistema recibe la notificación **sin intervención de personas**". El endpoint de notificación exige la sesión de un administrativo (`modules/turnos/router.py:159-171`) y el propio comentario lo reconoce: es provisorio hasta definir el canal (P7). Si el laboratorio de extracción no tiene persona que lo dispare, la muestra nunca pasa a Listo para retirar.
- **Telegram con bot** [deseo]: no hay ningún código (NO APLICA).
- **Esfuerzo:** L (el canal y su autenticación dependen de terceros y de P7). S para dejar un endpoint con clave de servicio en lugar de sesión de usuario.

### Escenario 29 · Solicitar el permiso del Ministerio · PARCIAL
- **Qué falta:**
  1. El episodio 1-2 dice que el **sistema** genera y envía el CSV al cerrar el lote. Hoy se hace cuando un administrativo lo pide (`modules/logistics/router.py:173-187`; FE `LotesPantalla.tsx` muestra el botón).
  2. El episodio 3: la API del Ministerio es un simulador **fijo en el módulo de logística** (`modules/logistics/ministry.py:138-155`, con `time.sleep(5)` dentro del request). El adaptador `integrations/ministerio_salud.py` no se usa en ningún lado y su versión real lanza `NotImplementedError` (`:32`). Cambiar `INTEGRACION_MINISTERIO_SALUD` no tiene efecto.
  3. La excepción "no se recibe el permiso" solo se puede probar con una falla técnica: el simulador siempre otorga.
- **Esfuerzo:** M para disparar la autorización al cerrarse el lote (y sacar el `sleep` del request); L para la integración real (decisión 1 de la especificación, contrato abierto).

### Escenario 30 · Cierre anticipado por Pompe urgente · PARCIAL
- **Qué falta:** el **episodio 5** (alertar al administrativo que hay un lote urgente para programar el retiro, [supuesto]). Buscado en `modules/logistics/*`, `modules/avisos/*` y `schema.sql`: no se notifica a nadie al cerrar por Pompe urgente. Solo hay una nota informativa en la pantalla de lotes (`LotesPantalla.tsx:304-310`) y la insignia "Pompe urgente" (`:260`).
- **Cumple:** cierre inmediato del lote con los estudios que tiene, lote nuevo cuando llega la siguiente muestra, un estudio posterior a "En viaje a Corea" va al lote siguiente (`schema.sql:2334-2346`, `:272-273`).
- **Esfuerzo:** S (aviso al rol administrativo al cerrar por `pompe_urgent`; ya existe `notify_role_safely`, `paciente.py:124`).

---

## d) Desvíos a documentar en el informe

| # | Desvío | Escenarios | Evidencia | Qué documentar |
|---|---|---|---|---|
| D-1 | **Mapa de laboratorios reemplazado por tarjetas con filtros** (provincia y búsqueda por nombre) | 20 | `TurnoPantalla.tsx:116`, `:253-305`; `docs/Especificacion_requerimientos_GenLab.md:221` y `docs/Casos_de_prueba_B.md:170` siguen pidiendo mapa | Actualizar M6-RF1 y los casos TU-01/TU-02/TU-15/TU-32 (`Casos_de_prueba_B.md:339`). |
| D-2 | **Pago real por Mercado Pago con cuotas** (máximo 6) en vez de pago simulado; el simulado solo existe si la integración está en simulador | 13 | `paciente.py:47-50`; `mercadopago.py:51`, `:100`, `:181-195`; `config.py:71-80` | La especificación lo marca fuera de alcance (`:425`). Documentar el cambio, las cuotas, la conversión USD→ARS (`MERCADOPAGO_USD_RATE`) y que las cuotas las maneja Mercado Pago (P14). |
| D-3 | **Confirmación del retiro FedEx por consulta (polling) a pedido del administrativo**, no por llamada de FedEx a la URL del lote | 32 | `service.py:628-688`; `Especificacion_requerimientos_GenLab.md:63` (pregunta abierta) | Cerrar la pregunta de la especificación con la decisión tomada. |
| D-4 | **Consulta automática al módulo de obras sociales** (`actualizar-estado`) además del registro manual, y se avisa al módulo la respuesta | 18 | `router.py:325-331`; `autorizacion.py:95-135`, `:153-186` | El escenario 18 y la especificación (`:425`) la declaran fuera de alcance. |
| D-5 | **Familiograma en SVG, sin guardar**, en vez de PDF asociado al paciente | 8 | `familiograma/service.py:187-202` | Depende del contrato del módulo externo. |
| D-6 | **Notificación de la muestra y registro de inasistencia a cargo de un administrativo** (con la pantalla "Simuladores") | 23, 24 | `turnos/router.py:153-171` | Es la resolución provisoria de P3 y P7. |
| D-7 | **Ministerio simulado dentro de logística y disparado a mano** | 29, 30 | `ministry.py:138-155` | Documentar que el adaptador `integrations/ministerio_salud.py` no está conectado. |
| D-8 | **El código por mail depende del dispositivo, no de la red** | 4 | `acceso/service.py:188-209` | Cerrar P12. |
| D-9 | **La regla de correspondencia clínica se resuelve en el CDSS externo** | 9 | `consulta_medica/service.py:64-99` | Declarar la delegación y cuál es la estrategia vigente. |
| D-10 | **Pago particular no disponible tras un rechazo o después de elegir obra social** | 12, 18 | `paciente.py:531-537`; `estado.py:14` | Es la resolución provisoria de P8. |
| D-11 | **Los genes de hallazgos secundarios cuentan para la tarifa** | 10, 11 | `servicio.py:50-65` | Resolución provisoria de P15. |
| D-12 | **El administrador general también ve el tablero** | — | `tablero/router.py:27` | Sin escenario. |
| D-13 | **Historia clínica con control de acceso entre médicos** y otras pantallas que no están en los 43 escenarios | — | `historia_clinica/router.py:23-55` | El escenario 42 es el historial de estados; esto es otra cosa. Conviene incluirlo en el informe como funcionalidad adicional. |

**Integraciones simuladas y los escenarios que dependen de ellas** (todas con `INTEGRACION_*=simulador` por defecto, `core/config.py:46-80`):

| Integración | Estado del adaptador real | Escenarios afectados |
|---|---|---|
| Avisos (MA7) | `AvisosReal` está implementado (`integrations/avisos.py:270-452`); el simulador, por defecto | 11, 13, 16, 18, 19, 22, 23, 25, 34, 36, 41 (y 1, 3 para las credenciales) |
| FedEx | `FedexReal` implementado. **Con simulador no se puede programar** (`service.py:559-564`) | 31, 32 |
| Ministerio de Salud | **No hay integración real**: el adaptador lanza `NotImplementedError` y no se usa; la logística tiene su simulador fijo | 29, 30, 31 (el permiso es requisito del retiro) |
| Optimización de recorrido | Real implementado (`optimizacion_recorrido.py:125-133`), pero solo lo usa el worker (`scripts/logistics_worker.py`) | 26 |
| Apigen | Real implementado (los `NotImplementedError` de `integrations/apigen.py:97`, `:106` son de la clase base abstracta) | 5, 10, 36, 39 |
| CDSS | Real implementado; simulador devuelve siempre FABRY | 9 |
| SNOMED, familiograma, cupones, obras sociales | Real implementado | 7, 8, 14-17, 12, 18 |
| Chatbot | Real implementado | 40 |
| Mercado Pago | Real implementado | 13 |

---

## e) Bugs e inconsistencias fuera de los escenarios

Se listan con evidencia y sin corregir.

1. **Credenciales de FedEx en un archivo versionado.** `.env.example` (versionado) tiene `FEDEX_USERNAME` y `FEDEX_PASSWORD` con valores que no son marcadores (líneas 43-44), y la URL real de la función de Supabase (línea 42). El resto de las claves están vacías. Rotar las credenciales y vaciar el ejemplo. *(No se transcriben acá.)*
2. **Feriados solo de 2026.** `modules/turnos/reglas.py`, constante `FERIADOS`: "Outside the listed years no day is a holiday". Hoy es 2026-12-09: desde el 2027 se ofrecerán turnos, órdenes del día y retiros FedEx en feriados. Lo usan `turnos_del_dia`, `logistics/generation.py:17` y `logistics/service.py:472`.
3. **Setting duplicado.** `core/config.py:64-65` declara dos veces `integracion_fedex`. Es inocuo hoy, pero indica un merge mal resuelto.
4. **Mercado Pago real con tasa por defecto 1,0.** `core/config.py:78`: si no se configura `MERCADOPAGO_USD_RATE`, se cobrarían 500 ARS por un presupuesto de 500 USD. Conviene que sea obligatorio cuando la integración es real.
5. **`time.sleep(5)` dentro de la petición HTTP de autorización del lote** (`modules/logistics/ministry.py:147`): bloquea un hilo del servidor por cada lote.
6. **Código muerto / desconectado.** `integrations/ministerio_salud.py` (nadie llama `obtener_ministerio_salud`), `app/models/` y `modules/logistica/` (carpetas vacías, el módulo real es `logistics/`), y `modules/notifications/mock_service.py` junto con `bioinformatica/mock_*.py` y `logistics/mock_*.py` (mocks de desarrollo en el árbol de producción; `bioinformatica/mock_reanalysis.py:12` importa `mock_delivery`).
7. **Pantalla vacía en el menú.** "Ubicación de una muestra en traslado" (`UbicacionMuestraPantalla.tsx`) aparece como opción del administrativo y no hace nada. Conviene ocultarla (`oculta: true` en `pantallas.ts`) hasta que haya integración.
8. **Enumeración de usuarios en el ingreso.** `acceso/service.py:155-171` devuelve "Cuenta bloqueada" y "todavía no fue aprobada" antes de validar la contraseña.
9. **Orden del día y recordatorios dependen de procesos aparte** (`scripts/logistics_worker.py`, `scripts/reminder_worker.py`). Si no están corriendo, no hay recorridos ni recordatorios, y el sistema no lo indica. Falta documentarlo en el despliegue.
10. **Reglas críticas de logística sin test** (lote de 10, cierre por Pompe, orden de paradas, entrega): son funciones SQL (`schema.sql:1703-2375`) y los tests usan repositorios simulados. Ver también que `docs/Casos_de_prueba_B.md` marca MU-04 como "Manual".
11. **Tests intermitentes bajo carga** en el frontend (`PresupuestosPantalla.test.tsx`, `inicio.test.tsx`, y los de `AutorizacionesPantalla`, `RemuestreoPantalla`, `AltaPacientePantalla`, `RegistroPantalla`, `TurnosPantalla` en corridas anteriores): fallan con la suite completa y pasan solos (timeout de 1 s de `findBy*`). Los 4 de `carrier/` fallan siempre en Windows por el formato de fecha del locale (`DailyRoutePage.test.tsx`, `RetiroDeMuestrasPantalla.test.tsx`): el código convierte con el locale del sistema, y el comportamiento depende de la máquina.
12. **Funciones SQL referenciadas y no versionadas**: `attach_study_raw_data` y `complete_study_analysis` (ver hallazgo grave 6). El resto de las funciones que usa el backend sí están en `schema.sql`.
13. **Cualquier médico puede escribir los familiares y pedir estudios de cualquier paciente** (ver "Permisos por rol"). No hay relación médico–paciente en el modelo.
14. **FedEx acepta las 18:00 en punto** (`logistics/service.py:479`), cuando el turnero cierra a las 18:00 y el último turno empieza a las 17:45.
15. **Documentación desactualizada.** `docs/Informe_nuevos_requerimientos_GenLab.md:36`, `:112-118`, `:144` describe el umbral de 2 ml como existente; `docs/Especificacion_requerimientos_GenLab.md:221` (mapa); `docs/Casos_de_prueba_B.md:170`, `:209`, `:339`.
16. **Los escenarios son 43**, pero el pedido habla de 41 (los 42 y 43 son los agregados por la cátedra).

---

## Método y límites

- Se leyeron los 43 escenarios completos (episodios, restricciones, excepciones y pendientes).
- La evidencia sale de lectura de código y de la ejecución de los tests existentes. No se ejecutó el seed, no se tocó Supabase ni se ejecutó el backend contra servicios externos.
- No se hizo verificación visual en un navegador (la extensión de Chrome no estaba disponible), así que lo de la interfaz (por ejemplo, que no haya mapa) se contrastó contra el código de los componentes y las dependencias.
- No se auditó el chatbot más allá del punto de contacto del escenario 40 (se pidió no tocarlo).
- Las funciones SQL (`schema.sql`) se leyeron pero no se ejecutaron. Se comparó la lista de funciones que llama el backend con las definidas en `supabase/*.sql` (16 nombres: 14 definidas, 2 sin definición, ver hallazgo 6): su comportamiento real depende de que la base compartida tenga aplicada la última versión del esquema.
