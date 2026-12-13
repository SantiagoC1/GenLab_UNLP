# Matriz de trazabilidad

Relaciona cada requerimiento de `docs/Especificacion_requerimientos_GenLab.md` con su escenario, su pantalla, su endpoint y su prueba. Se generó el 12/12/2026 sobre `develop` (`252e1fa`) con un script que lee la especificación, las pantallas (`frontend/src/roles/`), los routers (`backend/app/modules/*/router.py`), los casos de prueba (`docs/Casos_de_prueba_B.md`) y los tests (`backend/tests/`). El script no quedó en el repo.

## Cómo leerla

- **Escenario:** el número que aparece en el texto del requerimiento en la especificación. Vacío si el requerimiento no cita escenario.
- **Pantalla, Endpoint y Prueba** tienen dos niveles. Si el código o los casos de prueba nombran el requerimiento (por ejemplo `M4-RF6` en un comentario), se muestra **eso**. Si no, la celda dice **«módulo»** y aplica la lista de la cabecera del módulo: son las pantallas, los endpoints y los tests del módulo, no necesariamente de ese requerimiento. **Esa relación fina requerimiento a endpoint está «a confirmar con el grupo»**: el repo no la deja escrita para todos.
- **Casos** (solo M4, M5 y M6): los identificadores de `docs/Casos_de_prueba_B.md`, sección 13. Cada caso nombra su archivo de test.
- Los requerimientos marcados **[deseo]** o **[supuesto]** en la especificación conservan la marca en el resumen.
- Las pruebas del frontend (Vitest) están al lado de cada pantalla con el sufijo `.test.tsx`.
- Resultado de la corrida del 13/12/2026 sobre `develop` `827cc9a`: backend 2348 de 2348 pasan; chatbot 135 de 135; frontend 820 de 824 pasan; `tablero-vue/` 19 de 19, los 4 que fallan son de `frontend/src/roles/carrier/` y fallan en Windows por el formato de fecha del locale (ver `docs/Desvios.md`).


## M1. Acceso y usuarios

**Pantallas del módulo:** `frontend/src/roles/publico/IngresarPantalla.tsx`, `frontend/src/roles/publico/RegistroPantalla.tsx`, `frontend/src/roles/publico/ChangePasswordScreen.tsx`, `frontend/src/roles/administrador_general/AltaUsuarioPantalla.tsx`

**Endpoints del módulo:** 10 en `backend/app/modules/acceso/router.py`: `GET /acceso/catalogs`, `POST /acceso/register`, `POST /acceso/login`, `POST /acceso/verify-code`, `POST /acceso/change-password`, `GET /acceso/users`, `POST /acceso/users`, `POST /acceso/users/{user_id}/approve`, `POST /acceso/users/{user_id}/reject`, `POST /acceso/users/{user_id}/unblock`

**Tests del módulo (backend):** `test_access.py`, `test_dev_auth.py`, `test_validation.py`

| Requerimiento | Resumen | Escenario | Pantalla | Endpoint | Prueba |
|---|---|---|---|---|---|
| M1-RF1 | El sistema deberá permitir la autoalta de un médico tratante, un administrativo del laboratorio, un bioinformá… | 1 | `roles/publico/RegistroPantalla.tsx` | módulo | módulo |
| M1-RF2 | Para el médico tratante, el alta deberá pedir además la matrícula y las especialidades elegidas de un catálogo… |  | módulo | módulo | módulo |
| M1-RF3 | El sistema deberá rechazar un registro con mail ya existente o con datos obligatorios faltantes. |  | módulo | módulo | módulo |
| M1-RF4 | El administrador general deberá poder dar de alta usuarios de cualquier rol, excepto paciente, y el sistema de… | 2 | `roles/administrador_general/AltaUsuarioPantalla.tsx` | módulo | módulo |
| M1-RF5 | El sistema deberá permitir un solo transportista por provincia y rechazar el alta de un segundo **[supuesto]**… |  | módulo | módulo | módulo |
| M1-RF6 | El administrador general deberá aprobar o rechazar cada cuenta de autoalta, y una cuenta pendiente no podrá in… |  | módulo | módulo | módulo |
| M1-RF7 | El paciente deberá cambiar la contraseña inicial en su primer ingreso, antes de ver cualquier otra pantalla. S… | 3 | módulo | módulo | módulo |
| M1-RF8 | El ingreso deberá pedir un código de verificación enviado por mail cuando el dispositivo o la red sean nuevos… | 4 | módulo | módulo | módulo |
| M1-RF9 | El sistema deberá bloquear la cuenta tras 5 intentos fallidos consecutivos **[supuesto]**. |  | módulo | módulo | módulo |
| M1-RF10 | El código de verificación deberá vencer a los 10 minutos y permitir solicitar uno nuevo **[supuesto]**. |  | módulo | módulo | módulo |

## M2. Configuración médica

**Pantallas del módulo:** `frontend/src/roles/gerente_medico/PatologiasPantalla.tsx`, `frontend/src/roles/gerente_medico/EstrategiaCdssPantalla.tsx`

**Endpoints del módulo:** 6 en `backend/app/modules/config_medica/router.py`: `GET /config_medica/pathologies`, `GET /config_medica/apigen-pathologies`, `POST /config_medica/pathologies`, `GET /config_medica/cdss-strategy`, `PUT /config_medica/cdss-strategy`, `PUT /config_medica/pathologies/{pathology_id}/symptoms`

**Tests del módulo (backend):** `test_pathologies.py`, `test_pathology_model.py`, `test_cdss_strategy.py`, `test_symptoms.py`, `test_snomed_simulator.py`

| Requerimiento | Resumen | Escenario | Pantalla | Endpoint | Prueba |
|---|---|---|---|---|---|
| M2-RF1 | El sistema deberá permitir dar de alta una patología lisosomal con un síntoma cardinal y síntomas secundarios… | 5 | módulo | módulo | módulo |
| M2-RF2 | Los síntomas se cargarán con el buscador de SNOMED (M3-RF1), sin texto libre. |  | módulo | módulo | módulo |
| M2-RF3 | El sistema deberá impedir duplicar una patología existente. |  | módulo | módulo | módulo |
| M2-RF4 | El sistema deberá permitir modificar el síntoma cardinal y los síntomas secundarios de una patología. El cambi… | 6 | módulo | módulo | módulo |
| M2-RF5 | El sistema deberá permitir elegir la estrategia del CDSS entre las tres del PDF: patología con más síntomas co… |  | módulo | `PUT /config_medica/cdss-strategy` | módulo |
| M2-RF6 | Los genes de cada patología no se cargan acá: los mantiene Apigen. |  | módulo | módulo | módulo |

## M3. Consulta médica: pacientes y estudios

**Pantallas del módulo:** `frontend/src/roles/medico_tratante/AltaPacientePantalla.tsx`, `frontend/src/roles/medico_tratante/AltaEstudioPantalla.tsx`, `frontend/src/roles/medico_tratante/FamiliogramaPantalla.tsx`, `frontend/src/roles/medico_tratante/EstudiosPantalla.tsx`, `frontend/src/roles/medico_tratante/HistoriaClinicaPantalla.tsx`, `frontend/src/roles/paciente/HistoriaClinicaPantalla.tsx`

**Endpoints del módulo:** 19 en `backend/app/modules/consulta_medica, familiograma, historia_clinica/router.py`: `GET /consulta_medica/symptoms`, `GET /consulta_medica/patients`, `POST /consulta_medica/patients`, `GET /consulta_medica/state-times`, `GET /consulta_medica/studies/gene-search`, `GET /consulta_medica/studies/genes`, `POST /consulta_medica/studies`, `GET /consulta_medica/studies`, `GET /consulta_medica/my-studies`, `GET /consulta_medica/studies/{study_id}/history`, `GET /familiograma/kinships`, `GET /familiograma/patients/{patient_id}/relatives`, `PUT /familiograma/patients/{patient_id}/relatives`, `GET /familiograma/patients/{patient_id}/family-tree`, `GET /historia_clinica/doctors`, `GET /historia_clinica/access`, `POST /historia_clinica/access`, `GET /historia_clinica/patients`, `GET /historia_clinica/patients/{patient_id}`

**Tests del módulo (backend):** `test_patients.py`, `test_studies.py`, `test_family_tree.py`, `test_relatives_validation.py`, `test_my_studies.py`, `test_historia_clinica.py`

| Requerimiento | Resumen | Escenario | Pantalla | Endpoint | Prueba |
|---|---|---|---|---|---|
| M3-RF1 | El sistema deberá ofrecer un buscador de síntomas que consulte el servicio de SNOMED desde 3 letras, presente… | 7 | módulo | módulo | módulo |
| M3-RF2 | El sistema deberá permitir cargar el alta del paciente con DNI, nombre, apellido, fecha de nacimiento, teléfon… | 9 | módulo | módulo | módulo |
| M3-RF3 | El sistema deberá permitir indicar uno o más diagnósticos presuntivos y el tipo de sospecha (clínica o familia… |  | módulo | módulo | módulo |
| M3-RF4 | El dictado por voz del resumen de historia clínica queda como **[deseo]**. Si no está disponible, se escribe. |  | módulo | módulo | módulo |
| M3-RF5 | Todos los datos del alta serán obligatorios, salvo el familiograma. |  | módulo | módulo | módulo |
| M3-RF6 | En una sospecha clínica, el sistema deberá verificar la regla de correspondencia clínica (síntoma cardinal o d… |  | módulo | módulo | módulo |
| M3-RF7 | Si el DNI ya existe, el sistema deberá mostrar al paciente existente y continuar con el alta del estudio. |  | módulo | módulo | módulo |
| M3-RF8 | Al dar de alta al paciente, el sistema deberá enviarle sus credenciales por mail. |  | módulo | módulo | módulo |
| M3-RF9 | El sistema deberá permitir cargar familiares (parentesco, nombre, diagnóstico y síntomas) y obtener el familio… | 8 | módulo | módulo | módulo |
| M3-RF10 | El sistema deberá permitir solicitar un estudio para un paciente con una o más patologías sospechadas y obtene… | 10 | módulo | módulo | módulo |
| M3-RF11 | El médico podrá agregar genes manualmente. |  | módulo | módulo | módulo |
| M3-RF12 | El estudio quedará en estado Creado. Si entre las patologías está Pompe y el paciente tiene menos de 4 meses,… |  | módulo | módulo | módulo |
| M3-RF13 | Si Apigen no responde, el sistema no permitirá solicitar el estudio **[supuesto]**. |  | módulo | módulo | módulo |

## M4. Presupuesto, cobertura y pago

**Pantallas del módulo:** `frontend/src/roles/administrativo_laboratorio/PresupuestosPantalla.tsx`, `frontend/src/roles/administrativo_laboratorio/AutorizacionesPantalla.tsx`, `frontend/src/roles/paciente/CoberturaPantalla.tsx`, `frontend/src/roles/paciente/DemandaPantalla.tsx`, `frontend/src/roles/paciente/PagoPantalla.tsx`, `frontend/src/roles/paciente/PagoMercadoPagoPantalla.tsx`, `frontend/src/roles/paciente/PagoResultadoPantalla.tsx`, `frontend/src/roles/paciente/EstudiosPantalla.tsx`

**Endpoints del módulo:** 23 en `backend/app/modules/presupuesto_pago, facturacion/router.py`: `GET /presupuesto_pago/estudios-pendientes`, `GET /presupuesto_pago/estudios/{estudio_id}`, `POST /presupuesto_pago/estudios/{estudio_id}/presupuesto`, `GET /presupuesto_pago/mis-estudios`, `GET /presupuesto_pago/obras-sociales`, `POST /presupuesto_pago/mis-estudios/{estudio_id}/cobertura`, `GET /presupuesto_pago/modo-de-pago`, `POST /presupuesto_pago/mis-estudios/{estudio_id}/pago`, `GET /presupuesto_pago/registro-financiero`, `GET /presupuesto_pago/mis-estudios/{estudio_id}/pago-mercadopago`, `POST /presupuesto_pago/mis-estudios/{estudio_id}/pago-mercadopago`, `POST /presupuesto_pago/pago-mercadopago/confirmar`, `POST /presupuesto_pago/mis-estudios/{estudio_id}/pago-mercadopago/consultar`, `POST /presupuesto_pago/mis-estudios/{estudio_id}/cupon`, `POST /presupuesto_pago/mis-estudios/{estudio_id}/cupon-pdf`, `DELETE /presupuesto_pago/mis-estudios/{estudio_id}/cupon`, `GET /presupuesto_pago/autorizaciones-pendientes`, `POST /presupuesto_pago/estudios/{estudio_id}/autorizacion`, `POST /presupuesto_pago/estudios/{estudio_id}/autorizacion/actualizar-estado`, `POST /presupuesto_pago/mis-estudios/{estudio_id}/demanda`, `GET /presupuesto_pago/estudios/{estudio_id}/demanda`, `GET /facturacion/mis-comprobantes`, `GET /facturacion/estudios/{estudio_id}/comprobante`

**Tests del módulo (backend):** `test_tarifa.py`, `test_presupuesto.py`, `test_cobertura.py`, `test_autorizacion.py`, `test_demanda.py`, `test_pago.py`, `test_pago_cupon.py`, `test_pago_mercadopago.py`, `test_pago_simulado.py`, `test_importes_ars.py`, `test_facturacion.py`, `test_arca.py`, `test_propiedad_de_estudios.py`

| Requerimiento | Resumen | Escenario | Pantalla | Endpoint | Prueba |
|---|---|---|---|---|---|
| M4-RF1 | El administrativo deberá ver una bandeja de estudios Creados sin presupuesto y emitir el presupuesto. El impor… | 11 | `roles/administrativo_laboratorio/PresupuestosPantalla.tsx` | módulo | PR-01 a PR-12 |
| M4-RF2 | Al emitirse el presupuesto, el paciente deberá recibir un aviso **[supuesto]**. |  | módulo | módulo | PR-07 |
| M4-RF3 | El paciente deberá poder elegir la cobertura por obra social, ver la lista con el porcentaje de cobertura (MA6… | 12 | `roles/paciente/CoberturaPantalla.tsx` | módulo | CO-01, CO-02, CO-04 a CO-07, CO-13, CO-15, OR-01 a OR-04 |
| M4-RF4 | Si la obra social no figura en la lista, solo queda el pago particular **[supuesto]**. |  | módulo | módulo | CO-03, OR-05 |
| M4-RF5 | El paciente deberá poder pagar de forma particular con un pago simulado que se asienta en el registro financie… | 13 | `roles/paciente/PagoMercadoPagoPantalla.tsx`<br>`roles/paciente/PagoPantalla.tsx`<br>`roles/paciente/PagoResultadoPantalla.tsx` | módulo | MP-01 a MP-29, CU-25 a CU-27 |
| M4-RF6 | El paciente deberá poder aplicar un cupón de descuento adjuntando el PDF o su código. El sistema deberá consul… | 14 | módulo | módulo | CU-12 a CU-28, CR-02, CR-05, CR-10, CR-11, CR-14 |
| M4-RF7 | El administrativo deberá registrar la respuesta de la obra social como Autorizado o Rechazado, con el motivo e… | 18 | `roles/administrativo_laboratorio/AutorizacionesPantalla.tsx` | módulo | CO-08 a CO-13, CO-20 a CO-24, OR-06 a OR-13, OR-23 a OR-27 |
| M4-RF8 | El paciente con un estudio Rechazado deberá ver el motivo y poder adjuntar el PDF de la demanda para pedir la… | 19 | `roles/paciente/DemandaPantalla.tsx` | módulo | CO-16 a CO-21, OR-14 a OR-22 |
| M4-RF9 | Un estudio Autorizado se considera autorizado y pagado. |  | módulo | módulo | CO-08, CO-14, OR-06, OR-19 |

## M5. Cupones de descuento

**Pantallas del módulo:** `frontend/src/roles/gerente_medico/GenerarCuponesPantalla.tsx`, `frontend/src/roles/gerente_medico/AsignarCuponesMedicosPantalla.tsx`, `frontend/src/roles/medico_tratante/AsignarCuponPantalla.tsx`

**Endpoints del módulo:** 9 en `backend/app/modules/cupones/router.py`: `POST /cupones/generar`, `GET /cupones`, `GET /cupones/medicos`, `POST /cupones/asignar-a-medico`, `GET /cupones/mis-cupones`, `GET /cupones/mis-pacientes`, `POST /cupones/asignar-a-paciente`, `GET /cupones/asignados`, `GET /cupones/{codigo}/pdf`

**Tests del módulo (backend):** `test_cupones_generar.py`, `test_cupones_medico.py`, `test_cupones_paciente.py`, `test_cupones_real.py`

| Requerimiento | Resumen | Escenario | Pantalla | Endpoint | Prueba |
|---|---|---|---|---|---|
| M5-RF1 | El gerente médico deberá poder definir el descuento y la cantidad, y el sistema deberá pedirlos al módulo de c… | 15 | `roles/gerente_medico/GenerarCuponesPantalla.tsx` | módulo | CU-01 a CU-05, CU-28, CR-01, CR-03, CR-06, CR-12 |
| M5-RF2 | El gerente médico deberá poder asignar uno o más cupones Vigentes a un médico tratante buscado por nombre o ma… | 16 | `roles/gerente_medico/AsignarCuponesMedicosPantalla.tsx` | módulo | CU-06 a CU-08, CR-04, CR-06, CR-07 |
| M5-RF3 | El médico tratante deberá poder asignar un cupón disponible a un paciente. El sistema lo descontará de los dis… | 17 | `roles/medico_tratante/AsignarCuponPantalla.tsx`<br>`roles/paciente/PagoPantalla.tsx` | módulo | CU-09, CU-11, CR-07 a CR-09 |
| M5-RF4 | Si el médico no tiene cupones, la asignación se deshabilita. |  | `roles/medico_tratante/AsignarCuponPantalla.tsx` | módulo | CU-10 |
| M5-RF5 | Si el módulo de cupones rechaza la solicitud, el sistema informa el error y no muestra cupones nuevos. |  | módulo | módulo | CU-05, CR-13, CR-15 |

## M6. Turno y extracción

**Pantallas del módulo:** `frontend/src/roles/paciente/TurnoPantalla.tsx`, `frontend/src/roles/paciente/TurnosPantalla.tsx`, `frontend/src/roles/paciente/DocumentosPantalla.tsx`, `frontend/src/roles/administrativo_laboratorio/SimuladoresPantalla.tsx`, `frontend/src/roles/administrativo_laboratorio/RemuestreoPantalla.tsx`

**Endpoints del módulo:** 14 en `backend/app/modules/turnos/router.py`: `GET /turnos/laboratorios`, `GET /turnos/laboratorios/{laboratorio_id}/turnos-libres`, `GET /turnos/habilitados`, `POST /turnos/reservas`, `GET /turnos/mis-turnos`, `GET /turnos/{turno_id}/orden-extraccion`, `GET /turnos/{turno_id}/consentimiento-informado`, `POST /turnos/{turno_id}/cancelar`, `GET /turnos/agenda`, `POST /turnos/{turno_id}/inasistencia`, `POST /turnos/notificaciones-muestra`, `POST /turnos/estudios/{estudio_id}/remuestreo`, `GET /turnos/estudios/remuestreables`, `POST /turnos/estudios/{estudio_id}/remuestreo-administrativo`

**Tests del módulo (backend):** `test_turnos.py`, `test_turnos_cancelacion.py`, `test_turnos_documentos.py`, `test_turnos_inasistencia.py`, `test_turnos_muestra.py`, `test_turnos_remuestreo.py`, `test_appointment_reminders.py`, `test_feriados.py`

| Requerimiento | Resumen | Escenario | Pantalla | Endpoint | Prueba |
|---|---|---|---|---|---|
| M6-RF1 | El sistema deberá mostrar en un mapa los laboratorios de extracción (hay 100 en el país) y permitir elegir uno… | 20 | módulo | módulo | TU-01, TU-02, TU-15, TU-32 |
| M6-RF2 | Los turnos duran 15 minutos, para una persona, de lunes a viernes de 9 a 18, sin feriados. El sistema los gene… |  | módulo | `GET /turnos/laboratorios/{laboratorio_id}/turnos-libres` | TU-03 a TU-08 |
| M6-RF3 | Solo podrá sacar turno un estudio Pagado o Autorizado, o uno con una nueva reserva habilitada por cancelación,… |  | módulo | `GET /turnos/habilitados` | TU-11, TU-12, RE-11 |
| M6-RF4 | Al reservar, el estudio pasará a Turno sacado, se programará un recordatorio por mail y se publicarán la orden… |  | módulo | módulo | TU-09, TU-10, TU-12, TU-16 a TU-19, TU-33 |
| M6-RF5 | Si el turno se ocupa antes de reservarlo, el sistema deberá mostrar los turnos libres actualizados. |  | `roles/paciente/TurnoPantalla.tsx` | módulo | TU-13, TU-14 |
| M6-RF6 | El paciente deberá poder descargar la orden de extracción (fecha, hora, laboratorio e indicaciones) y el conse… | 21 | módulo | módulo | TU-20, TU-21 |
| M6-RF7 | El paciente deberá poder cancelar un turno futuro sin costo, y el estudio vuelve al estado previo **[supuesto]… | 22 | módulo | módulo | TU-22 a TU-27 |
| M6-RF8 | El sistema deberá registrar una inasistencia, avisar la cantidad acumulada y permitir reprogramar. Al llegar a… | 23 | `roles/paciente/TurnosPantalla.tsx` | módulo | TU-28 a TU-31 |
| M6-RF9 | El sistema deberá recibir, sin intervención de personas, la notificación del laboratorio de extracción con el… | 24 | módulo | módulo | MU-01 a MU-10 |
| M6-RF10 | Si la muestra llega a Corea con mala calidad, el administrativo del laboratorio deberá poder pedir un remuestr… | 25 | `roles/administrativo_laboratorio/RemuestreoPantalla.tsx` | módulo | RE-01 a RE-17, MU-03, TU-27 |

## M7. Logística y envío a Corea

**Pantallas del módulo:** `frontend/src/roles/carrier/RetiroDeMuestrasPantalla.tsx`, `frontend/src/roles/carrier/EntregaDeMuestrasPantalla.tsx`, `frontend/src/roles/carrier/DailyRoutePage.tsx`, `frontend/src/roles/administrativo_laboratorio/LotesPantalla.tsx`, `frontend/src/roles/administrativo_laboratorio/RetiroFedexPantalla.tsx`, `frontend/src/roles/administrativo_laboratorio/UbicacionMuestraPantalla.tsx`

**Endpoints del módulo:** 11 en `backend/app/modules/logistics/router.py`: `GET /logistics/daily-route`, `POST /logistics/daily-route/stops/{laboratory_id}/pickup`, `GET /logistics/delivery/status`, `POST /logistics/delivery`, `GET /logistics/batches`, `GET /logistics/batches/{batch_id}/studies`, `GET /logistics/fedex/holidays`, `POST /logistics/batches/{batch_id}/schedule-pickup`, `POST /logistics/batches/{batch_id}/refresh-pickup`, `POST /logistics/batches/{batch_id}/authorize`, `GET /logistics/batches/{batch_id}/documents/{document_type}`

**Tests del módulo (backend):** `test_logistics_generation.py`, `test_logistics_pickup_service.py`, `test_logistics_pickup_router.py`, `test_logistics_repository.py`, `test_logistics_scheduler.py`, `test_logistics_worker.py`, `test_ministry_authorization.py`, `test_fedex_horario.py`

| Requerimiento | Resumen | Escenario | Pantalla | Endpoint | Prueba |
|---|---|---|---|---|---|
| M7-RF1 | Cada día hábil, el sistema deberá enviar al módulo de optimización (MA9) las direcciones de los laboratorios c… | 26 | módulo | módulo | módulo |
| M7-RF2 | En fines de semana y feriados no se genera orden del día. Si no hay muestras, el sistema lo informa. |  | módulo | módulo | módulo |
| M7-RF3 | El recorrido es fijo: el transportista no puede reordenar ni saltear paradas. |  | módulo | módulo | módulo |
| M7-RF4 | El transportista deberá registrar el retiro de cada parada y el sistema pasará esas muestras a En camino al la… | 27 | módulo | módulo | módulo |
| M7-RF5 | El transportista deberá registrar su llegada al laboratorio central. El sistema pasará los estudios a En labor… | 28 | módulo | módulo | módulo |
| M7-RF6 | El lote se cierra solo al llegar a 10 estudios. Un lote incompleto queda abierto, aunque termine el día. |  | módulo | módulo | módulo |
| M7-RF7 | Si entra un estudio Pompe urgente, el sistema cerrará el lote con los estudios que tenga y abrirá otro (escena… | 30 | módulo | módulo | módulo |
| M7-RF8 | Al cerrar un lote, el sistema deberá generar el CSV de pacientes, enviarlo a la API del Ministerio de Salud, r… | 29 | módulo | módulo | módulo |
| M7-RF9 | El administrativo deberá poder programar el retiro de un lote autorizado, eligiendo día y hora de 9 a 18 en dí… | 31 | módulo | módulo | módulo |
| M7-RF10 | Cuando FedEx retire el paquete, el sistema pasará el lote y sus estudios a En viaje a Corea y sellará el lote… | 32 | módulo | módulo | módulo |
| M7-RF11 | Si FedEx no confirma la programación o la señal de retiro no llega, el lote mantiene su estado. |  | módulo | módulo | módulo |
| M7-RF12 | El administrativo deberá poder consultar la ubicación de una muestra en traslado en un mapa **[deseo]** (escen… | 33 | `roles/administrativo_laboratorio/UbicacionMuestraPantalla.tsx` | módulo | módulo |

## M8. Bioinformática y resultados

**Pantallas del módulo:** `frontend/src/roles/administrativo_laboratorio/DatosCrudosPantalla.tsx`, `frontend/src/roles/bioinformatico/AnalisisPantalla.tsx`, `frontend/src/roles/bioinformatico/EstudiosDisponiblesPantalla.tsx`, `frontend/src/roles/medico_tratante/ResultadoPantalla.tsx`, `frontend/src/roles/medico_tratante/ReanalisisPantalla.tsx`, `frontend/src/roles/paciente/ResultadoPantalla.tsx`

**Endpoints del módulo:** 19 en `backend/app/modules/bioinformatica/router.py`: `GET /bioinformatica/studies/in-transit`, `POST /bioinformatica/studies/{study_id}/raw-data`, `GET /bioinformatica/studies/available`, `POST /bioinformatica/studies/{study_id}/assign`, `GET /bioinformatica/analyses`, `GET /bioinformatica/analyses/{analysis_id}`, `GET /bioinformatica/analyses/{analysis_id}/raw-data`, `GET /bioinformatica/analyses/{analysis_id}/variant-catalog`, `POST /bioinformatica/analyses/{analysis_id}/variants`, `DELETE /bioinformatica/analyses/{analysis_id}/variants/{variant_id}`, `POST /bioinformatica/analyses/{analysis_id}/complete`, `GET /bioinformatica/physician/studies/{study_id}/result`, `GET /bioinformatica/physician/studies/{study_id}/result/pdf`, `GET /bioinformatica/patient/studies/{study_id}/result`, `GET /bioinformatica/patient/studies/{study_id}/result/pdf`, `GET /bioinformatica/physician/reanalysis/pathologies`, `POST /bioinformatica/physician/studies/{study_id}/reanalysis/preview`, `POST /bioinformatica/physician/studies/{study_id}/reanalysis`, `GET /bioinformatica/physician/studies/{study_id}/reanalysis`

**Tests del módulo (backend):** `test_bioinformatics_reanalysis.py`, `test_pdf_brand.py`

| Requerimiento | Resumen | Escenario | Pantalla | Endpoint | Prueba |
|---|---|---|---|---|---|
| M8-RF1 | El administrativo deberá poder adjuntar los datos crudos a cada estudio En viaje a Corea. El sistema los asoci… | 34 | módulo | módulo | módulo |
| M8-RF2 | El bioinformático deberá ver la lista de estudios disponibles, con los Pompe urgente primero y el resto por or… | 35 | módulo | módulo | módulo |
| M8-RF3 | Al tomar un estudio, el sistema lo asigna, lo pasa a En análisis por un bioinformático y lo quita de la lista… |  | módulo | módulo | módulo |
| M8-RF4 | Por cada gen con hallazgos, el bioinformático deberá elegir la variante de las que devuelve Apigen. La clasifi… | 36 | módulo | módulo | módulo |
| M8-RF5 | Al finalizar el análisis, con o sin variantes, el sistema deberá generar el PDF del resultado, pasar el estudi… |  | módulo | módulo | módulo |
| M8-RF6 | El médico deberá poder ver el resultado, las variantes con su clasificación y descargar el PDF (escenario 37). | 37 | `roles/medico_tratante/EstudiosPantalla.tsx`<br>`roles/medico_tratante/ResultadoPantalla.tsx` | módulo | módulo |
| M8-RF7 | El paciente deberá descargar el PDF desde la plataforma. El resultado no se envía por mail (escenario 38). | 38 | `roles/paciente/ResultadoPantalla.tsx` | módulo | módulo |
| M8-RF8 | El médico deberá poder solicitar un reanálisis con una nueva patología sospechada, sin nueva extracción, con l… | 39 | `roles/medico_tratante/ReanalisisPantalla.tsx` | módulo | módulo |

## M9. Avisos

**Pantallas del módulo:** `frontend/src/roles/comun/AvisosPantalla.tsx`

**Endpoints del módulo:** 3 en `backend/app/modules/avisos/router.py`: `GET /avisos`, `GET /avisos/pendientes`, `GET /avisos/{notification_id}`

**Tests del módulo (backend):** `test_avisos_servicio.py`, `test_avisos_router.py`, `test_avisos_simulador.py`, `test_avisos_user_notifications.py`, `test_avisos_study_notifications.py`, `test_avisos_repositorio_supabase.py`

| Requerimiento | Resumen | Escenario | Pantalla | Endpoint | Prueba |
|---|---|---|---|---|---|
| M9-RF1 | El sistema deberá indicar que hay avisos pendientes y mostrar una lista según el rol (escenario 41). | 41 | módulo | módulo | módulo |
| M9-RF2 | Abrir un aviso deberá llevar a la pantalla del estudio relacionado. |  | módulo | módulo | módulo |
| M9-RF3 | Los avisos al paciente se envían por mail y se muestran en la plataforma, nunca al celular. |  | módulo | módulo | módulo |
| M9-RF4 | Si no hay avisos, la lista se muestra vacía. |  | módulo | módulo | módulo |

## M10. Integraciones con módulos externos

**Pantallas del módulo:** no aplica (se prueba por los adaptadores)

**Endpoints del módulo:** no aplica (los adaptadores de `backend/app/integrations/` no exponen endpoints propios)

**Tests del módulo (backend):** `test_integraciones.py`, `test_real_integrations.py`, `test_integration_robustness.py`, `test_resilient_http.py`, `test_obras_sociales_real.py`, `test_cupones_real.py`, `test_avisos_real.py`, `test_mercadopago_cliente.py`

| Requerimiento | Resumen | Escenario | Pantalla | Endpoint | Prueba |
|---|---|---|---|---|---|
| M10-RF1 | Cada módulo externo deberá consumirse a través de un adaptador con una interfaz propia, de modo que el contrat… |  | módulo | módulo | módulo |
| M10-RF2 | Cada adaptador deberá tener un simulador local con datos de ejemplo, activable por configuración. |  | módulo | módulo | módulo |
| M10-RF3 | Ante la caída de un módulo externo, el sistema deberá informar el error al usuario y no perder el trabajo ya c… |  | módulo | módulo | CR-12 a CR-14, OR-25, OR-26 |
| M10-RF4 | El sistema deberá incluir un panel que simule a los actores sin acceso a la plataforma: laboratorio de extracc… |  | `roles/administrativo_laboratorio/SimuladoresPantalla.tsx`<br>`roles/administrativo_laboratorio/simuladores/LaboratorioExtraccionSimulador.tsx` | módulo | módulo |

## M11. Chatbot para el paciente (módulo adicional 8)

**Pantallas del módulo:** `frontend/src/components/ChatbotPopup.tsx`

**Endpoints del módulo:** 1 en `backend/app/modules/chatbot/router.py`: `POST /chatbot/messages`

**Tests del módulo (backend):** `test_chatbot.py`

| Requerimiento | Resumen | Escenario | Pantalla | Endpoint | Prueba |
|---|---|---|---|---|---|
| M11-RF1 | El servicio deberá exponer un endpoint que reciba la consulta del paciente en texto y devuelva la respuesta en… |  | módulo | módulo | módulo |
| M11-RF2 | El servicio deberá responder en español sobre estudios genéticos: qué es un exoma clínico, cómo es el proceso… |  | módulo | módulo | módulo |
| M11-RF3 | Ante una consulta fuera del alcance, el servicio deberá indicar que solo responde sobre estudios genéticos y n… |  | módulo | módulo | módulo |
| M11-RF4 | El servicio no deberá dar un diagnóstico, interpretar el resultado individual de un paciente ni recomendar tra… | 40 | módulo | módulo | módulo |
| M11-RF5 | Las respuestas deberán basarse en una base de conocimiento curada. Si no hay información suficiente, el servic… |  | módulo | módulo | módulo |
| M11-RF6 | El servicio deberá aceptar un identificador de conversación opcional para mantener el contexto de los mensajes… |  | módulo | módulo | módulo |
| M11-RF7 | El servicio no deberá recibir ni guardar datos personales identificables del paciente **[supuesto]**. |  | módulo | módulo | módulo |
| M11-RF8 | Si el servicio no está disponible, deberá devolver un error claro para que la aplicación consumidora informe q… | 40 | módulo | módulo | módulo |
| M11-RF9 | El servicio deberá limitar el largo de la consulta y la cantidad de consultas por consumidor. |  | módulo | módulo | módulo |
| M11-RF10 | El servicio deberá registrar las consultas y las respuestas, sin datos personales, para evaluar su calidad **[… |  | módulo | módulo | módulo |
| M11-RF11 | El servicio deberá tener documentada su API (formato de pedido y respuesta, errores y ejemplo de uso) para los… |  | módulo | módulo | módulo |
| M11-RF12 | Nuestra plataforma deberá incluir una ventana de chat en la vista del paciente, reutilizable por otros grupos… |  | módulo | módulo | módulo |
| M11-RF13 | El servicio deberá poder desplegarse por separado de la plataforma, para que los demás grupos lo consuman aunq… |  | módulo | módulo | módulo |

## M12. Historial de estados y auditoría

**Pantallas del módulo:** `frontend/src/roles/administrador_general/AuditoriaPantalla.tsx`, `frontend/src/components/StudyHistory.tsx`

**Endpoints del módulo:** 1 en `backend/app/modules/auditoria/router.py`: `GET /auditoria`

**Tests del módulo (backend):** `test_auditoria.py`, `test_study_history.py`, `test_change_study_state.py`, `test_state_history_guard.py`, `test_study_state_atomic.py`

| Requerimiento | Resumen | Escenario | Pantalla | Endpoint | Prueba |
|---|---|---|---|---|---|
| M12-RF1 | Cada cambio de estado de un estudio deberá guardar el estado anterior, el nuevo, la fecha y hora y quién lo hi… | 42 | módulo | módulo | módulo |
| M12-RF2 | El médico tratante, el paciente y el administrativo del laboratorio deberán poder ver el historial de estados… |  | módulo | módulo | módulo |
| M12-RF3 | El historial deberá indicar cuánto duró el estado anterior en cada cambio (escenario 42). | 42 | módulo | módulo | módulo |
| M12-RF4 | El sistema deberá poder informar el tiempo promedio que tardan los estudios entre dos estados, para el tablero… |  | módulo | módulo | módulo |
| M12-RF5 | El sistema deberá registrar las altas y modificaciones de pacientes y de familiares con la fecha y hora, el us… | 43 | módulo | módulo | módulo |
| M12-RF6 | El administrador general deberá poder consultar la auditoría, de la más reciente a la más antigua, y filtrarla… | 43 | módulo | módulo | módulo |
| M12-RF7 | Los lotes se suman a la auditoría cuando el módulo de logística los guarde en la base **[supuesto]**. |  | módulo | módulo | módulo |
| M12-RF8 | La historia clínica (el resumen de texto) la ve la cuenta del paciente, el médico tratante que lo dio de alta… |  | módulo | módulo | módulo |
| M12-RF9 | Cada autorización y cada lectura de un médico queda en la auditoría, con quién, cuándo y de qué paciente **[su… |  | módulo | módulo | módulo |

## Fuera de la especificación (sin requerimiento propio)

| Funcionalidad | Pantalla | Endpoint | Prueba |
|---|---|---|---|
| Tablero de gerencia (`docs/Tablero_gerencia.md`) | `frontend/src/roles/gerente_medico/TableroPantalla.tsx` | `GET /tablero/tiempos`, `/cuellos-de-botella`, `/caja`, `/retrasos-de-pago`, `/deudas` (`backend/app/modules/tablero/router.py`) | `backend/tests/test_tablero.py` |
| Tablero de BI (#153, D-15; `docs/estudio/12_tablero_bi.md`) | `tablero-vue/src/components/DashboardView.vue` (app aparte) | `GET /tablero-bi/filtros`, `/ultima-carga`, `/resumen`, `/metricas`, `/estudios` (`backend/app/modules/tablero_bi/router.py:46-81`); warehouse `supabase/warehouse.sql` | `backend/tests/test_tablero_bi.py` (32), `backend/tests/test_access.py` (`allowed_roles`), `tablero-vue/src/lib/*.test.ts` (19). Cubre también el tiempo promedio hasta el resultado (`avg_days_to_result`), un caso de M12-RF4 |
| Comprobante simulado de ARCA (`docs/ARCA_SIMULADO.md`) | `ComprobanteButton` en las pantallas de pago | `GET /facturacion/mis-comprobantes`, `GET /facturacion/estudios/{estudio_id}/comprobante` | `backend/tests/test_arca.py`, `test_facturacion.py`, `test_facturacion_mercadopago.py` |
| Seed de datos de demostración | no aplica | no aplica | `backend/tests/test_seed.py` |
