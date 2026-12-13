# 09. Recorrido de un estudio, de la solicitud al informe

## En 1 minuto

Un estudio nace cuando el médico lo solicita y termina cuando el bioinformático emite el resultado. En el medio pasa por 12 estados (`backend/app/core/enums.py`), cinco roles humanos y varios módulos externos. Este es el hilo conductor para contar el proyecto: **solicitud, presupuesto, cobertura o pago, turno, muestra, retiro, entrega, lote, permiso, FedEx, Corea, análisis, informe**.

```mermaid
stateDiagram-v2
    [*] --> Creado: médico solicita
    Creado --> Pagado: pago particular (Mercado Pago)
    Creado --> Autorizado: obra social autoriza
    Creado --> Rechazado: obra social rechaza
    Rechazado --> Autorizado: demanda aceptada
    Pagado --> TurnoSacado: paciente saca turno
    Autorizado --> TurnoSacado
    TurnoSacado --> Pagado: cancela turno
    TurnoSacado --> ListoParaRetirar: se recibe la muestra
    ListoParaRetirar --> EnCaminoAlLaboratorioCentral: transportista retira
    EnCaminoAlLaboratorioCentral --> EnLaboratorioCentral: transportista entrega
    EnLaboratorioCentral --> EnViajeACorea: FedEx retira el lote
    EnViajeACorea --> EnElAreaDeBioinformatica: datos crudos
    EnElAreaDeBioinformatica --> EnAnalisisPorUnBioinformatico
    EnAnalisisPorUnBioinformatico --> ResultadoDisponible
    EnAnalisisPorUnBioinformatico --> TurnoSacado: ADN insuficiente
```

(Transiciones tomadas de `backend/app/modules/presupuesto_pago/estado.py:12-30`. Cancelar el turno devuelve al estado anterior, Pagado o Autorizado.)

## Etapa por etapa

| # | Qué pasa | Rol | Estado | Módulos externos | Dónde |
|---|---|---|---|---|---|
| 1 | El médico da de alta el paciente (con el familiograma si corresponde) y pide el estudio. Se carga síntomas con SNOMED, el CDSS sugiere patologías y APIGen da los genes. Se calcula si es Pompe urgente (menos de 4 meses) | Médico tratante | **Creado** | SNOMED, CDSS, APIGen, Familiograma, Avisos | `modules/consulta_medica/service.py:38,73,228,245`; `modules/familiograma/service.py` |
| 2 | El administrativo emite el presupuesto (importe en USD según la cantidad de genes) | Administrativo | Creado | Avisos | `presupuesto_pago/servicio.py:54`, `tarifa.py` |
| 3a | **Con obra social:** el paciente elige cobertura, se crea la solicitud, y el administrativo registra la autorización o el rechazo. Si rechaza, hay reautorización con demanda | Paciente, administrativo | Autorizado o Rechazado | Obras sociales | `presupuesto_pago/autorizacion.py:193,219`, `paciente.py` |
| 3b | **Pago particular:** el paciente aplica un cupón (opcional) y paga con Mercado Pago, en cuotas si quiere. Se emite el comprobante simulado | Paciente | **Pagado** | Cupones, Mercado Pago, ARCA (simulado) | `presupuesto_pago/mercadopago.py:206`, `facturacion/servicio.py` |
| 4 | El paciente elige un laboratorio de extracción (tarjetas) y un turno libre. El recordatorio sale por el worker | Paciente | **TurnoSacado** | Avisos | `turnos/servicio.py:149`, `scripts/reminder_worker.py` |
| 5 | El laboratorio de extracción informa la muestra. Si es insuficiente o mala, el administrativo pide un remuestreo y el paciente vuelve a sacar turno sin costo | Administrativo | **ListoParaRetirar** (o vuelve a TurnoSacado) | Avisos | `turnos/servicio.py:320`, `turnos/remuestreos.py` |
| 6 | La ruta diaria del transportista se genera sola a la hora configurada. El transportista confirma el retiro de muestras y luego la entrega | Transportista | **EnCaminoAlLaboratorioCentral** y luego **EnLaboratorioCentral** | Optimización de recorrido, Avisos | `logistics/scheduler.py`, RPC `register_route_pickup` y `register_route_delivery` |
| 7 | Al entregar, cada estudio entra al lote abierto. El lote se cierra con 10 estudios o antes, si hay un Pompe urgente. Se avisa a los administrativos | Sistema | EnLaboratorioCentral | Avisos | RPC `register_route_delivery` (`schema.sql:2118,2361-2384`); `logistics/service.py:265-285` |
| 8 | El administrativo autoriza el lote: se genera el CSV de pacientes y el permiso del Ministerio (simulado) | Administrativo | EnLaboratorioCentral | Ministerio (simulado) | `logistics/router.py:184`, `logistics/ministry.py`, RPC `authorize_batch_atomic` |
| 9 | El administrativo programa el retiro en FedEx (día y hora hábiles) y consulta el estado. Cuando FedEx informa RETIRADO, el lote y sus estudios pasan a Corea | Administrativo | **EnViajeACorea** | FedEx | `logistics/service.py:581,673,724` |
| 10 | Vuelven los datos crudos y el administrativo los carga | Administrativo | **EnElAreaDeBioinformatica** | Avisos | RPC `attach_study_raw_data` (`schema.sql:3264`) |
| 11 | Un bioinformático toma el estudio, registra las variantes con APIGen y confirma el diagnóstico. Si el ADN no alcanza, se pide remuestreo y el estudio vuelve a TurnoSacado | Bioinformático | **EnAnalisisPorUnBioinformatico** | APIGen | RPC `assign_study_analysis`, `register_analysis_variant`; `bioinformatica/service.py` |
| 12 | Se cierra el análisis, se genera el informe en PDF y el paciente y el médico lo ven | Bioinformático | **ResultadoDisponible** | Avisos | RPC `complete_study_analysis` (`schema.sql:3336`); `bioinformatica/report.py` |
| 13 | Opcional: el médico puede pedir un reanálisis con otras patologías, que es una solicitud aparte y no cambia el estado | Médico | ResultadoDisponible | APIGen | RPC `request_study_reanalysis` (`schema.sql:3920`); `bioinformatica/router.py:350-364` |

## Cosas para decir en voz alta

- **El estado es uno solo a la vez.** Pompe urgente no es estado, es una prioridad que adelanta el cierre del lote.
- **Los cambios de estado nunca son sueltos:** pasan por `change_study_state_atomic` o por una RPC que además asienta el historial.
- **El flujo de FedEx exige FedEx real** (ver `06_integraciones.md`). Con simulador, el administrativo no puede programar el retiro: tenerlo presente para la demo y confirmarlo con el grupo.
- **Tiempos entre estados:** el tablero los calcula con `study_state_history` (`docs/Tablero_gerencia.md`). El tablero de BI toma el día de `ResultadoDisponible` de la misma tabla para calcular los días hasta el resultado (`warehouse.sql:217-221`).

## Dónde ver esto funcionando

El guion de la demo (10 a 15 minutos) está en `docs/Recorrido_demo.md`, con los datos que carga el seed. Cubre presupuesto, cobertura, cupón, pago con Mercado Pago en cuotas, turno, muestra y remuestreo. Los pasos del guion son los 8 de la sección 3 (presupuesto hasta el segundo turno). El lote, el Ministerio, FedEx y la bioinformática no tienen paso en ese guion (a confirmar con el grupo si se muestran aparte). Ojo: la sección 7 de ese documento ("Qué no se muestra") dice que historia clínica, auditoría y ARCA no existen, y hoy sí existen: está desactualizada.

## No verificado

- El orden exacto de los pasos 5 y 7 contra el comportamiento en producción (leído del SQL y del servicio, no ejecutado).
