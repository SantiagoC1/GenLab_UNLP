# Informe de cierre: nuevos requerimientos del PO y módulos externos

> Autor: Santi (integrante B, grupo 5). Fecha del relevamiento: 26/11/2026. Borrador para revisión, sin commitear.
> No se creó ningún issue, rama ni PR. Todo lo de "issues nuevos" es una propuesta a confirmar.

## 0. Cómo se hizo y qué no se verificó

- **Fuente de verdad:** `origin/develop` (commit `243d57f`, merge del PR #85, 24/11). La rama actual `feature/ux-layout` apunta al mismo commit. `main` quedó en `a51af7a`, **146 commits atrás de develop**: lo que se entregue tiene que pasar por develop a main antes del coloquio.
- **Issues y PRs:** `gh` no está instalado, así que se leyeron por la API pública de GitHub: 53 issues (#1 a #53) y 31 PRs (#54 a #85, salvo #75). No hay PRs abiertos. El único cerrado sin mergear es el #76 (`feature/chatbot-supabase`).
- **No se ejecutaron** los tests ni la aplicación, y **no se probó ningún servicio de otro grupo**. El `.env` local no define URL ni clave de ninguna integración (solo Supabase, `SECRET_KEY` y las URL del front). Lo que se dice de "conectado de verdad" sale de leer el adaptador y sus tests con HTTP simulado (`backend/tests/test_real_integrations.py`).
- El chatbot (CB1 a CB7) y la parte de UX/UI no se analizaron, como se pidió.

### 0.1 Dónde los docs y el código no coinciden (lo más importante primero)

| # | Qué dicen los docs | Qué hay en el código | Impacto |
|---|---|---|---|
| D1 | El reparto asigna 4.x, 5.x y 6.x a B como funcionalidad terminada. | Presupuesto, pago, cupones, turnos, muestras y remuestreos usan **repositorios en memoria con datos de ejemplo** (`RepositorioEstudiosEnMemoria`, `RepositorioTurnosEnMemoria`, `RepositorioCuponesEnMemoria`). Ninguno toca Supabase. Los TODO de cada archivo lo dicen. Las tablas `budgets`, `authorizations`, `coupons`, `payments`, `appointments` y `samples` existen en `supabase/schema.sql` pero nada escribe en ellas. | Un estudio que da de alta el médico (tabla `studies`, módulo de A) **no aparece** en la bandeja de presupuestos. El recorrido de punta a punta solo funciona con los estudios 1 a 3 que carga `dev_demo.py` con `DEV_AUTH=true`. Es la brecha más grande y condiciona casi todos los requerimientos nuevos. |
| D2 | `consulta_medica/service.py::change_study_state` se documenta como "el único camino para cambiar el estado" y que lo llaman pago, turnos, logística y bioinformática. | Solo lo llaman sus propios tests. Pago y turnos cambian el estado en su repositorio en memoria (`estado.py` duplica la tabla de transiciones). | El historial de estados en base (`study_state_history`) solo registra el alta del estudio. |
| D3 | Issues #7 a #16 (tareas de A) y #30 (6.5) figuran abiertos. | El código de todos está en develop (6.5 entró con los PRs #72 y #79). | Hay que cerrar el #30 o reabrirlo con el alcance nuevo (ver 4.2). |
| D4 | Issues #32 a #46 (tareas de C) figuran cerrados. | La app principal solo expone `/logistics/daily-route` y los `/ping` de bioinformática y avisos. El resto está en `mock_*.py` y en `backend/dev_logistics.py` (app de desarrollo aparte). | No es mío, pero afecta lo que se puede mostrar el 30/11 (MA9, MA10 y MA7 no se consumen). |
| D5 | T6 (§5 y §6) dice "verificar contrato real" para MA1, MA2, MA4 y MA5, y el README (línea 113) dice que los contratos reales no están cerrados. | Hay clientes reales con tests para esos cuatro (PRs #83, #84, #85). | Texto desactualizado. |
| D6 | M3-RF9: el familiograma se obtiene "en PDF" y, si el módulo falla, "el alta continúa con el familiograma vacío". | El módulo devuelve un SVG en base64 (`svg_base64`). Si falla, el endpoint responde 503 y los familiares ya cargados no se pierden. | Ajustar el texto (ver sección 3). |
| D7 | Reparto: 3.2 y 3.4 son de A. | Los PRs #83, #84 y #85 salieron de la rama/cuenta `SantiagoC1`. | Confirmar a quién se le cuentan los puntos. No cambia nada técnico. |

## 1. Requerimientos nuevos del PO contra el estado real

Estado: **hecho**, **parcial** o **falta**.

| # | Requerimiento | Estado | Evidencia | Brecha concreta |
|---|---|---|---|---|
| 1 | Pago en cuotas con estado (pagada, vencida, pendiente) | **Falta** | No hay ninguna referencia a cuotas en backend, front ni esquema. `PagarEntrada` solo trae `metodo` (tarjeta de crédito, débito o transferencia) y `PagoSalida` representa un único pago (`presupuesto_pago/schemas.py`). Tabla `payments` sin plan ni vencimientos. | Modelar plan de pagos y cuotas (monto, vencimiento, estado). "Vencida" se deriva de la fecha, no hace falta un proceso. Pantalla de cuotas del paciente y vista en el registro financiero. Regla de cuándo el estudio pasa a Pagado (primera cuota o todas). Cómo se aplica el cupón (sobre el total, antes de dividir). Depende de D1. |
| 2 | Billetera virtual real con Mercado Pago | **Falta** | Solo un comentario en `presupuesto_pago/schemas.py:70` ("Mercado Pago would replace these methods in the future"). La spec lo deja fuera de alcance. | Adaptador `PagosIntegracion` con simulador y cliente real (credenciales de **prueba** de Mercado Pago, creadas por nosotros), creación del cobro, confirmación del resultado y asiento en el registro financiero. Cuidado con la confirmación: si se usa notificación por webhook hace falta una URL pública durante la demo (alternativa: consultar el estado al volver a la plataforma). Verificar el flujo exacto en la documentación vigente de Mercado Pago antes de estimar en firme. |
| 3 | Historia clínica con permisos | **Falta** (los datos existen) | El resumen clínico se guarda al dar de alta (`patients.clinical_summary`, `consulta_medica/service.py:175`) pero **ningún endpoint lo devuelve**: `find_by_dni` y `find_by_id` piden columnas mínimas a propósito. No hay tabla de permisos. | Endpoint de lectura con regla de acceso (paciente o su cuenta si es menor, médico tratante del paciente, médicos autorizados). Tabla de autorizaciones sin borrado. Selector de médicos (ya hay búsqueda por nombre o matrícula en cupones, reutilizable). Cartel de confirmación antes de otorgar, con confirmación también exigida por la API. Definir qué incluye "historia clínica". |
| 4 | (Opcional) Factura con ARCA en homologación | **Falta** | Sin referencias. | Hace falta CUIT, certificado y punto de venta de prueba, que no tenemos. Es lo primero que se recorta. |
| 5 | Familiograma: familiar que se hace el estudio queda linkeado por DNI | **Parcial** | `relatives.dni` (opcional, indexado) y `familiograma/service.py` calcula `linked_patient_id` al leer, cruzando con `patients.dni` (PR #85). `FamiliogramaPantalla.tsx:111` muestra qué familiares ya son pacientes. | El vínculo se ve solo desde el paciente original. Falta: (a) el lado inverso (el familiar, ya paciente, no ve que figura en la tabla del original ni se le propone cargarlo), (b) ofrecer el vínculo al dar de alta un paciente cuyo DNI coincide con un familiar cargado, (c) decidir si el vínculo debe persistirse (hoy se calcula al leer, a propósito, para sobrevivir al reemplazo de la lista). |
| 6 | Remuestreo sin umbral de 2 ml; lo pide el administrativo tras la mala calidad en Corea | **Parcial** | Existe el remuestreo (PR #73): `turnos/servicio.py::recibir_muestra` con `VOLUMEN_MINIMO_ML = 2.0` (`turnos/reglas.py`), `solicitar_remuestreo_por_adn` solo para el bioinformático y solo en `EnAnalisisPorUnBioinformatico`. Transiciones en `presupuesto_pago/estado.py`: la única vuelta a `TurnoSacado` sale de ese estado. | Quitar el umbral (toda muestra recibida pasa a Listo para retirar). Nuevo caso: el administrativo pide el remuestreo con un motivo, desde un estado a definir (`EnViajeACorea` o `EnElAreaDeBioinformatica`). Eso agrega una **transición nueva** al modelo de estados (de A) y obliga a sacar el estudio de su lote. El mail a Corea no se modela. Falta tabla de remuestreos (el esquema no la tiene). |
| 7 | Auditoría de Estudio, Sample set y Paciente | **Falta** (precedente parcial) | Solo hay `created_at` por tabla, `study_state_history` (cambios de estado, con `changed_by`) y `app_settings.updated_by`. | Registro de cambios con fecha, hora, usuario y qué cambió, incluida la alta. El backend escribe con la service role, así que un trigger de base no sabe quién es el usuario: el registro tiene que escribirse desde la capa de acceso a datos. Ver 5.1. |
| 8 | Historial de tiempos entre estados | **Parcial** | Tabla `study_state_history` con `from_state`, `to_state`, `changed_at` e índice por estudio. | Hoy solo la escribe el alta del estudio (`consulta_medica/repository.py`), por D2. Falta que pago, turnos y logística pasen por `change_study_state`, y una vista o endpoint que calcule la duración entre estados consecutivos. Ojo con los ciclos (cancelación y remuestreo vuelven a `TurnoSacado`): cada paso por un estado es una visita distinta. |

## 2. Módulos externos que consumimos (MA1 a MA10, sin MA8)

Clasificación: **Conectado de verdad** (cliente real con URL y clave por configuración; sin probar contra el servicio vivo), **Solo simulador**, **Parcial** (faltan métodos del contrato) o **Sin adaptador**. Los 9 tienen adaptador. El **grupo dueño no figura** en `docs/` ni en el repo en ningún caso: hay que pedirlo.

Convención de configuración: `INTEGRACION_<NOMBRE>=simulador|real` (todas en `simulador` por defecto, `core/config.py`).

| Módulo | Grupo dueño | Estado | Evidencia | Qué falta para conectarlo de verdad | Tarea o issue que lo toca |
|---|---|---|---|---|---|
| **MA1 Familiograma** | No figura | **Conectado de verdad** | `integrations/familiograma.py` (`FamiliogramaReal`: GET `/parentescos`, POST de personas con `opciones.reglaSospecha`, cabecera `x-api-key`, manejo del 422). Variables: `INTEGRACION_FAMILIOGRAMA`, `FAMILIOGRAMA_URL`, `FAMILIOGRAMA_APIKEY`. Tests con HTTP simulado. Se usa en `familiograma/service.py`. | Probarlo contra el servicio vivo (con URL y clave que no están en el repo). `generar_familiograma` nunca recibe `regla_sospecha`: queda siempre en "desactivada". La spec habla de PDF y el módulo devuelve SVG. | 3.2 (#14), de A. Solo indicar. |
| **MA2 SNOMED** | No figura | **Conectado de verdad** | `integrations/snomed.py` (`SnomedReal`: GET con `q` y `limite=50`, cabeceras `X-API-Key` y `x-region` fija `us-east-1`; pagina de nuestro lado). Variables: `INTEGRACION_SNOMED`, `SNOMED_URL` (endpoint completo), `SNOMED_APIKEY`. Se usa en `consulta_medica/service.py`. | Probarlo contra el servicio vivo. Confirmar que `x-region` fija es lo que pide el otro grupo. | 3.1 (#13), de A. |
| **MA3 Cupones** | No figura | **Solo simulador** | `integrations/cupones.py`: `CuponesReal` lanza `NotImplementedError` en los tres métodos. El simulador guarda cupones en memoria (`CUP-0001...`). Se usa en `cupones/servicio.py` y `presupuesto_pago/paciente.py`. Sin variables propias (el `.env.example` no tiene `CUPONES_URL` ni clave). | Contrato, URL y clave. Agregar `CUPONES_URL` y `CUPONES_APIKEY` a `Settings` y al `.env.example`. Mapear los estados del módulo (`Vigente`, `Utilizado`, `Vencido` en nuestra tabla) a los suyos. | **Mío:** 5.1 (#21), 5.2 (#22), 5.3 (#23), 4.4 (#20). Issue nuevo N6. |
| **MA4 CDSS** | No figura | **Conectado de verdad** | `integrations/cdss.py` (`CdssReal`: PUT `/configuracion/estrategia` y POST `/diagnostico`, `X-API-Key`; mapea nuestras 3 estrategias a `MAYOR_CANTIDAD_SINTOMAS`, `MAYOR_CANTIDAD_CARDINALES`, `MENOR_DIFERENCIA`). Variables: `INTEGRACION_CDSS`, `CDSS_URL` (termina en `/api/v1`), `CDSS_APIKEY`. | Probarlo contra el servicio vivo. Ojo: la estrategia es una sola por grupo y se fija antes de cada consulta, así que dos consultas simultáneas con estrategias distintas se pisarían. | 3.3 (#15), de A. |
| **MA5 Apigen** | No figura | **Parcial** | `integrations/apigen.py`: `ApigenReal` implementa `genes_por_patologia` (RPC), `listar_patologias`, `buscar_genes` y hallazgos secundarios (PostgREST). `variantes_por_gen` y `confirmar_diagnostico` lanzan `NotImplementedError`. `bioinformatica/mock_service.py` importa `ApigenSimulador` directo. Variables: `INTEGRACION_APIGEN`, `APIGEN_URL` (termina en `/rest/v1`), `APIGEN_APIKEY`. | Los dos métodos de variantes y diagnóstico (los usa bioinformática) y la forma de pedirlos. Hoy el módulo de bioinformática ni pasa por el adaptador. | 3.4 (#16) de A, 8.3 (#42) de C. Solo indicar. |
| **MA6 Obras sociales** | No figura | **Solo simulador** | `integrations/obras_sociales.py`: `ObrasSocialesReal` lanza `NotImplementedError`. El simulador devuelve una sola obra social fija ("Obra social de ejemplo", 70%). `dar_de_alta_estudio` se usa en `presupuesto_pago/paciente.py:108`; **`estado_autorizacion` no lo llama nadie**. Sin variables propias. | Contrato, URL y clave, y la **decisión 2** (ver sección 2.1). Agregar `OBRAS_SOCIALES_URL` y `OBRAS_SOCIALES_APIKEY`. | **Mío:** 4.2 (#18), 4.5 (#24), 4.6 (#25). Issue nuevo N7. |
| **MA7 Avisos** | No figura | **Solo simulador** | `integrations/avisos.py`: `AvisosReal` lanza `NotImplementedError`. Lo usan acceso, consulta médica, cupones, turnos y presupuesto (todo mail). Sin variables propias. | Contrato, URL, clave y canales. **Riesgo:** con `INTEGRACION_AVISOS=real` hoy falla el alta de usuarios por el administrador (`acceso/service.py` revierte el usuario si el aviso no sale). La lista de avisos dentro de la plataforma (M9) es de C y está solo como mock (`notifications/mock_service.py`). | 9.1 (#45), de C. Solo indicar; yo lo consumo en 4.x y 6.x. |
| **MA9 Optimización de recorrido** | No figura | **Solo simulador** | `integrations/optimizacion_recorrido.py`: el simulador devuelve las direcciones en el mismo orden, el real lanza `NotImplementedError`. **Ningún módulo llama a `ordenar_recorrido`**: la ruta diaria sale del mock de logística. Sin variables propias. | Contrato, URL, clave, formato de direcciones. Y que logística use el adaptador. | 7.1 (#32), de C. Solo indicar. |
| **MA10 FedEx** | No figura | **Solo simulador** | `integrations/fedex.py`: `FedexReal` lanza `NotImplementedError` (la propia T6 lo dice). **Nadie llama a `programar_retiro` ni a `consultar_estado`**: el flujo usa `logistics/mock_fedex.py`, un simulador aparte. Sin variables propias. | Contrato, URL, clave y la **decisión 3** (ver 2.1). Que logística use el adaptador en lugar del mock. | 7.6 (#37) y 7.7 (#38), de C. Solo indicar. |

Aparte de los nueve, el Ministerio de Salud (`integrations/ministerio_salud.py`) es **nuestro** simulador (el real lanza `NotImplementedError`) y no entra en la cuenta.

**Resumen:** 3 conectados de verdad (MA1, MA2, MA4), 1 parcial (MA5), 5 solo con simulador (MA3, MA6, MA7, MA9, MA10). De los 5 solo simulados, **2 son míos (MA3 y MA6)**.

### 2.1 Decisiones abiertas de la spec que afectan a estos módulos

- **Decisión 2, Obras sociales (MA6):** el módulo ofrece una web de autorización propia, pero el escenario 18 asume que el administrativo registra la respuesta por teléfono. Hoy implementé lo segundo (`AutorizacionesPantalla`, `POST /estudios/{id}/autorizacion`), y `estado_autorizacion` del adaptador no se usa. Si rige la web del otro grupo, cambia 4.5 (pasaría a consultar o recibir el estado) y desaparece la pantalla del administrativo. Bloquea N7.
- **Decisión 3, FedEx (MA10):** el módulo devuelve una URL para consultar el estado, pero el escenario 32 asume que FedEx avisa. Es de C, pero afecta a mi remuestreo nuevo (qué pasa con un lote ya "En viaje a Corea").
- **Decisión 1** (contrato de cada módulo) sigue abierta para MA3, MA6, MA7, MA9 y MA10, y es la que mantiene en `NotImplementedError` a los cinco.

### 2.2 Qué pedirle a cada grupo (no se inventó ninguna URL ni clave)

| Módulo | Pedir | Quién lo cierra según el reparto |
|---|---|---|
| MA3 Cupones | URL base y clave de API (nombre de la cabecera). Contrato de obtener, validar y marcar como usado: campos, estados posibles, formato de vencimiento, errores. Si el PDF y el QR los genera el módulo o los generamos nosotros. Si hay entorno de prueba para no gastar cupones reales. | B (yo) |
| MA6 Obras sociales | URL y clave. Contrato de listar obras sociales con porcentaje, alta de estudio (qué campos, además de nombre y fecha) y consulta del estado de autorización. Si hay webhook. Quién registra la autorización (decisión 2). Lista de obras sociales de prueba. | B (yo) |
| MA7 Avisos | URL y clave. Canales disponibles (mail, WhatsApp, Telegram) y formato de destinatario. Límites de envío. Un modo de prueba que no mande mails reales. | C |
| MA9 Optimización | URL y clave. Si recibe direcciones en texto o coordenadas, cuál es el punto de partida, qué devuelve (lista ordenada o índices) y el máximo de paradas. | C |
| MA10 FedEx | URL y clave. Formato de día, hora y lugar y zona horaria. Qué devuelve la URL de estado y qué estados tiene. Si hay aviso de retiro (decisión 3). | C |
| MA1, MA2, MA4, MA5 | Confirmar que las claves y URL vigentes sigan válidas hasta el coloquio y quién las tiene guardadas. Apigen: endpoints de variantes y de confirmación de diagnóstico. MA1: si hay que usar `reglaSospecha`. | A (y C para Apigen) |
| Mercado Pago (no es de otro grupo) | No hay nada que pedir a un grupo: las credenciales de prueba las crea nuestro grupo en una cuenta propia. Hay que decidir quién la abre. | B (yo) |

## 3. Puntos de la especificación que quedan desactualizados

Cada ítem lleva el texto nuevo propuesto. Los que dependen de una respuesta del PO se marcan con **[a confirmar]**.

**3.1 Alcance, "Queda a nuestro cargo" (tabla de alcance, último párrafo)**
- Hoy: "…la API simulada del Ministerio de Salud, el simulador del laboratorio de extracción (Telegram) y el pago simulado."
- Propuesto: "…la API simulada del Ministerio de Salud y el simulador del laboratorio de extracción (Telegram). El pago se hace con Mercado Pago en ambiente de prueba, con un simulador para desarrollar sin conexión."

**3.2 Requisitos técnicos, "Queda fuera del alcance" (última sección)**
- Hoy: "Queda fuera del alcance: pago real (se integraría Mercado Pago), consulta automática a la obra social, incidentes de transporte y firma digital del consentimiento."
- Propuesto: "Queda fuera del alcance: pago con dinero real (Mercado Pago se integra solo en ambiente de prueba), consulta automática a la obra social, incidentes de transporte, firma digital del consentimiento y la comunicación con Corea, que se hace por mail y no se modela."

**3.3 M4-RF5 (pago particular)**
- Hoy: "El paciente deberá poder pagar de forma particular con un pago simulado que se asienta en el registro financiero (escenario 13). A futuro se integraría Mercado Pago."
- Propuesto: "El paciente deberá poder pagar de forma particular con su billetera virtual de Mercado Pago, en ambiente de prueba, y el pago se asienta en el registro financiero (escenario 13)."
- Nuevos, a continuación (**[a confirmar]** cantidad de cuotas, interés y vencimientos):
  - M4-RF10. "El paciente deberá poder pagar el importe del presupuesto, con el cupón ya aplicado, en una o más cuotas. Cada cuota tiene importe y fecha de vencimiento."
  - M4-RF11. "Cada cuota tendrá un estado: **pendiente** (no pagada y no vencida), **pagada** o **vencida** (no pagada y con la fecha de vencimiento pasada)."
  - M4-RF12. "El estudio pasa a **Pagado** cuando [primera cuota pagada | todas las cuotas pagadas]. **[a confirmar]**"
  - M4-RF13 [deseo]. "Al pagarse un estudio, el sistema emitirá la factura mediante el servicio de ARCA en ambiente de homologación."
- M4-RF9 ("Un estudio Autorizado se considera autorizado y pagado") sigue igual para la obra social. Aclarar que no aplica a cuotas.

**3.4 M4, Notas y escenario 13**
- Agregar el pendiente "qué pasa si una cuota vence y el estudio ya tiene turno" a las Notas, y reemplazar en el escenario 13 la restricción "el pago es simulado… A futuro se integrará Mercado Pago".

**3.5 M3-RF9 (familiograma)**
- Hoy: "…cargar familiares (parentesco, nombre, diagnóstico y síntomas) y obtener el familiograma en PDF del módulo MA1. Si el módulo falla, el alta continúa con el familiograma vacío."
- Propuesto: "…cargar familiares (parentesco, nombre, apellido, sexo, edad, si falleció, diagnósticos y síntomas, y opcionalmente el DNI) y obtener el familiograma como imagen SVG del módulo MA1. Si el módulo falla, el sistema informa el error y conserva los familiares cargados."
- Nuevo M3-RF14: "Si el DNI de un familiar coincide con el de un paciente, el sistema los vincula automáticamente, y el vínculo se muestra en la tabla de familiares del paciente original **[y en la del familiar, a confirmar]**."
- Nuevos M3-RF15 a RF18 (historia clínica): "La historia clínica de un paciente solo la ven el propio paciente (o su padre o madre si es menor), su médico tratante y los médicos que el paciente haya autorizado. El paciente puede autorizar a uno o más médicos elegidos de la lista de médicos. Antes de otorgar el permiso el sistema pide una confirmación. Un permiso otorgado no se puede quitar."

**3.6 M6-RF9 (notificación de la muestra)**
- Hoy: "…pasar el estudio a Listo para retirar si hay al menos 2 ml."
- Propuesto: "El sistema deberá recibir, sin intervención de personas, la notificación del laboratorio de extracción con el estudio y el volumen de la muestra, y pasar el estudio a Listo para retirar. El volumen se registra pero no condiciona el paso."

**3.7 M6-RF10 (remuestreo)**
- Hoy: "Con menos de 2 ml, o con ADN insuficiente informado por el bioinformático, el sistema deberá habilitar un remuestreo sin costo y sin crear un estudio nuevo, y avisar al médico y al paciente."
- Propuesto: "Si la muestra llega a Corea con mala calidad, el administrativo del laboratorio deberá poder pedir un remuestreo del estudio, indicando el motivo. El sistema habilita una nueva reserva sin costo y sin crear un estudio nuevo, saca el estudio de su lote y avisa al médico y al paciente. La comunicación con Corea se hace por mail y el sistema no modela a su administrativo. **[a confirmar]** si el ADN insuficiente informado por el bioinformático sigue siendo un camino válido."
- Tocar también: escenarios 24 y 25 (la restricción de 2 ml y el motivo "volumen menor a 2 ml"), la nota "Remuestreo por ADN: bioinformático" de Permisos de M6 (agregar al administrativo), la regla de `MOTIVO_VOLUMEN` en `turnos/reglas.py` y el diagrama de estados de T6 (nueva flecha hacia `TurnoSacado`).

**3.8 Requisitos técnicos, registro de acceso**
- Hoy: "…registro de quién abrió cada estudio [supuesto]."
- Propuesto: agregar "El sistema registra las modificaciones de Estudio, Sample set y Paciente con fecha, hora, usuario y detalle de lo que cambió, incluida la fecha de alta, y permite consultarlas **[dónde: ver 5.1]**. El sistema conserva el historial de cambios de estado de cada estudio para calcular el tiempo entre estados."

**3.9 Otros textos que quedaron viejos (no son de la spec)**
- README línea 113: "Los contratos reales todavía no están cerrados…" ya no vale para MA1, MA2, MA4 y MA5.
- T6 §5 (columna "Estado observado") y §6: actualizar MA1, MA2, MA4, MA5 y la fila de pago.
- Reparto, descripciones de 4.3 ("pagar de forma particular"), 6.5 y 6.6.

## 4. Foco en mis tareas

Escala de puntos 1 a 5, la misma del reparto. Con "N" numero las propuestas nuevas (provisorio, para no pisar los IDs del reparto). La carga de trabajo del reparto era de unos 45 puntos para siete semanas, y quedan 11 días: no todo entra (ver 6).

### 4.1 Issues existentes que cambian

| Issue | Estado hoy | Qué cambia | Puntos extra |
|---|---|---|---|
| 4.1 Presupuesto (#17) | Cerrado, en memoria | Pasa a leer y escribir `budgets` y `studies`. Lo absorbe N1, no cambia la funcionalidad. | 0 |
| 4.2 Cobertura (#18) | Cerrado, simulador | Pasa a depender de la decisión 2 y del contrato de MA6. Lo absorbe N7. | 0 |
| 4.3 Pago particular (#19) | Cerrado, simulado | Se reabre: cuotas (N3) y billetera de Mercado Pago (N4). El pago único actual queda como caso de una cuota. | ver N3 y N4 |
| 4.4 Cupón (#20) | Cerrado | El descuento se aplica sobre el total antes de dividir en cuotas, y el cupón se marca como usado al **confirmar el plan** o al pagar la primera cuota **[a confirmar]**. | +1 |
| 4.5 Autorización (#24) y 4.6 Demanda (#25) | Cerrados | Dependen de la decisión 2. La persistencia la absorbe N1. | 0 |
| 5.1 a 5.3 Cupones (#21 a #23) | Cerrados, en memoria | Persistencia en N1. El cliente real de MA3 es N6. | 0 |
| 6.1 a 6.4 Turnos (#26 a #29) | Cerrados, en memoria | Solo persistencia (N2). | 0 |
| 6.5 Notificación de la muestra (#30) | **Abierto**, código mergeado | Quitar el umbral de 2 ml: toda muestra recibida va a Listo para retirar, el volumen solo se guarda. Cerrar o reabrir con ese alcance. | +1 |
| 6.6 Remuestreo (#31) | Cerrado | Lo reemplaza N5 (lo pide el administrativo, sin umbral). | ver N5 |
| T3 Datos de demo (#3) | Abierto | Sumar un estudio con plan de cuotas (una pagada, una vencida y una pendiente), un estudio con remuestreo pedido por el administrativo, una historia clínica con médicos autorizados y, si se hace, cambios auditados. Además, que los datos de demo estén **en la base** y no solo en memoria. | +2 |
| T5 Casos de prueba (#5) | Abierto | Casos nuevos de cuotas, Mercado Pago, remuestreo, historia clínica y auditoría. | +2 |

### 4.2 Issues nuevos propuestos (sin crear)

| ID | Tarea | Puntos | Depende de | Notas |
|---|---|---|---|---|
| **N1** | Persistir presupuesto, cobertura, pago, cupones y autorizaciones en Supabase, y cambiar los estados con `change_study_state` (reemplaza los repositorios en memoria de 4.x y 5.x) | **4** | T1 (tabla `studies`, ya existe) | Es la base de todo lo demás y arregla D1 y D2. Hay que reescribir los tests que hoy usan el repositorio en memoria. Dejar la implementación en memoria solo para `DEV_AUTH`. |
| **N2** | Persistir turnos, muestras y remuestreos (tabla nueva de remuestreos; `appointments` y `samples` ya existen) | **3** | N1 | El índice único `appointments_one_per_slot` ya garantiza un solo paciente por turno. |
| **N3** | Plan de cuotas: tablas de plan y cuotas, cálculo de vencimientos, estado derivado (pagada, vencida, pendiente), pantalla del paciente y columna en el registro financiero | **4** | N1; decisiones del PO (cantidad, interés, vencimientos, cuándo pasa a Pagado) | Sin interés es mucho más simple. Con interés, +1. |
| **N4** | Billetera virtual con Mercado Pago en ambiente de prueba: adaptador con simulador y cliente real, cobro de cada cuota, confirmación y asiento | **5** | N3; cuenta y credenciales de prueba nuestras | El punto crítico es cómo nos enteramos del pago durante la demo (webhook con URL pública, o consulta al volver). Si no entra, el simulador actual cubre la demo. |
| **N5** | Remuestreo pedido por el administrativo (motivo, transición nueva, sacar el estudio del lote, avisos), pantalla de administrativo y sin umbral de 2 ml | **3** | N2; **coordinar con A** (transición nueva en el modelo de estados) y con **C** (el lote) | Reemplaza a 6.6. |
| **N6** | Cliente real de Cupones (MA3) | **2** | Contrato, URL y clave del otro grupo | Bloqueado por datos. |
| **N7** | Cliente real de Obras sociales (MA6) y definición de quién registra la autorización | **3** | Contrato, URL y clave; **decisión 2** | Bloqueado por datos. Si rige la web del otro grupo, se agrega consultar el estado y se retira la pantalla del administrativo (+1). |
| **N8** | Factura con ARCA en homologación [deseo] | **5** | N4; CUIT, certificado y punto de venta de prueba | Lo primero que se recorta. |

Total mío: N1 a N7 = 24 puntos, más 6 de los cambios (4.4, 6.5, T3, T5) = **30 puntos**, y N8 aparte (5). Con la capacidad real de 11 días no entra todo.

## 5. Lo transversal o sin dueño: a decidir por el grupo

No los asigné ni los estimo como tareas de otra persona. Los puntos son orientativos para decidir quién los toma. "Base de T1" quiere decir que dependen de la tabla `studies`, de `study_state_history` y de `change_study_state` (módulo de A) y de que las demás partes pasen por ahí (N1 es lo mío).

| Tema | Qué es | Puntos orientativos | ¿Depende de la base de T1? |
|---|---|---|---|
| Auditoría de Estudio, Sample set y Paciente | Tabla de registro de cambios y escritura desde la capa de datos | 4, más 1 por entidad | **Sí.** Estudio y Paciente viven en tablas de A; el Sample set no existe como tal (ver 7). |
| Historial de tiempos entre estados | Vista o endpoint de duraciones sobre `study_state_history` | 2 | **Sí.** Solo sirve si pago, turnos, logística y bioinformática cambian el estado por `change_study_state`. Hoy no lo hacen. |
| Permisos de historia clínica | Tabla de autorizaciones, lectura con reglas, lista de médicos y confirmación | 4 | Parcial. Usa `patients` y `users`, que ya existen. No depende del estado del estudio. |
| Vínculo de familiar por DNI | Lado inverso y propuesta al dar de alta | 2 | No. Es sobre `relatives` y `patients`. |
| Transición nueva del remuestreo en el modelo de estados | Agregar la flecha hacia `TurnoSacado` en `estado.py`, en `core/enums.py` si corresponde y en T6 | 1 | **Sí**, y A tiene que aprobarla (regla del CONTRIBUTING). La tomo yo dentro de N5 si el grupo acepta. |

### 5.1 Dónde mostrar la auditoría (propuesta)

1. **Pantalla "Auditoría"** para el administrador general, con filtros por entidad, usuario y fecha, y una línea por cambio: fecha y hora, usuario, entidad, campo, valor anterior y valor nuevo. Es la forma de cumplir "registrar" sin depender de que cada rol abra la ficha.
2. **Pestaña "Historial de cambios"** dentro del detalle del estudio y del paciente, visible solo para administrativo y administrador general. Es la misma consulta filtrada por entidad.
3. La **fecha de alta** se guarda como un primer evento "alta" de cada registro nuevo. Para los registros anteriores se muestra el `created_at` de la tabla, sin inventar quién los creó.
4. Mecanismo: como el backend escribe con la service role, un trigger de base no sabe quién es el usuario de la plataforma. Conviene una función única `registrar_cambio(entidad, id, usuario, antes, despues)` llamada desde los repositorios, y que la tabla no admita modificar ni borrar.

Recomendación: la pantalla (1) primero. Alcanza para mostrarla en el coloquio.

## 6. Prioridad, recortes y presentación

### 6.1 Hasta el lunes 30/11 (4 días)

1. **N1** (4): es lo único que vuelve real el recorrido. Sin esto, un estudio creado por el médico no llega a mis pantallas.
2. **N5** (3), versión mínima: quitar el umbral, endpoint y pantalla del administrativo. Hay que hablar antes con A (transición) y con C (lote).
3. **N3** (4) sin interés y con vencimientos fijos, aunque sea con pago simulado de cada cuota. Es lo que más se ve en pantalla.

Son 11 puntos en 4 días: es el máximo realista. Si N1 se complica, hacer N3 y N5 sobre el repositorio en memoria y dejar N1 para después del 30/11, avisando que la demo usa datos de ejemplo.

### 6.2 Hasta el coloquio 7/12

4. N1 terminado si quedó pendiente, **N2** (3).
5. **T3** (2): datos de demo en la base, con el recorrido de la presentación cargado.
6. **T5** (2) y los textos de la sección 3.
7. **N4** (5) en ambiente de prueba, si hay cuenta de prueba y alguien resuelve la confirmación.
8. **N6** y **N7** (5 en total) solo si llegan contrato, URL y clave. Si no, quedan como simuladores y se dice con claridad en la defensa.
9. Lo transversal (sección 5): lo que el grupo acepte.

### 6.3 Qué recortar primero, en orden

1. N8 (factura ARCA).
2. N4 (Mercado Pago real): queda el pago simulado con cuotas.
3. N6 y N7 (clientes reales): quedan los simuladores, documentados como "sin contrato cerrado".
4. Auditoría completa: queda solo el historial de estados que ya existe.
5. Lado inverso del vínculo por DNI.

No recortar: N1, N3, N5 y T3.

### 6.4 Qué conviene tener andando para mi parte de la presentación (10 a 15 min)

Un recorrido continuo con un estudio creado desde cero:

1. El médico da de alta el estudio (se ve en mi bandeja, gracias a N1).
2. El administrativo emite el presupuesto.
3. El paciente aplica un cupón y arma el plan de cuotas; se ven las cuotas pendiente, pagada y vencida.
4. El paciente paga una cuota (Mercado Pago de prueba si entró; si no, simulado, dicho con claridad).
5. Saca turno y la notificación de la muestra la pasa a Listo para retirar (sin umbral).
6. El administrativo pide un remuestreo y el paciente ve que puede volver a sacar turno, sin costo.
7. Cierre: la tabla de integraciones de la sección 2 (3 conectadas, 1 parcial, 5 con simulador y por qué).

Mostrar la tabla de módulos es útil: deja claro qué es real y qué falta, y evita que se pregunte por MA3 o MA6 sin respuesta.

## 7. Dudas

**Para el PO**
1. ¿"Sample set" es el lote de 10 estudios (`batches`) o la muestra de sangre de un estudio (`samples`)? Cambia qué se audita. Hoy no existe una entidad con ese nombre.
2. Cuotas: ¿cantidad fija o la elige el paciente? ¿con interés o sin interés? ¿qué vencimientos (mensuales, fechas fijas)? ¿puede reprogramar una cuota vencida? ¿qué pasa con un turno ya sacado si una cuota vence?
3. ¿El estudio pasa a Pagado con la primera cuota o con todas? Esto decide cuándo puede sacar turno.
4. ¿El cupón se aplica sobre el total? ¿Y la cobertura parcial de la obra social (pendiente P14) se paga en cuotas la diferencia?
5. Mercado Pago: ¿alcanza con ambiente de prueba, con usuarios de prueba? ¿Las cuotas son nuestras (cada cuota se paga por separado) o se usa el financiamiento propio de Mercado Pago?
6. Historia clínica: ¿incluye solo el resumen y los síntomas, o también estudios y resultados? ¿Un médico autorizado ve todo o solo lo clínico? ¿El permiso es por paciente o por estudio? Si el paciente es menor, ¿otorga el padre o madre?
7. "El permiso no se puede quitar": ¿ni siquiera si el médico deja de ejercer o el paciente cambia de médico? ¿Cada acceso a la historia debe quedar registrado?
8. Remuestreo: ¿desde qué estado puede pedirlo el administrativo (viaje a Corea, área de bioinformática, ambos)? ¿Se avisa a Corea solo por mail fuera del sistema? ¿Qué pasa con el lote ya sellado y con el permiso del Ministerio? ¿Sigue valiendo el remuestreo por ADN del bioinformático?
9. Auditoría: ¿quién la consulta (administrador general, administrativo)? ¿Por cuánto tiempo se guarda? ¿Se audita también la lectura de datos o solo las modificaciones?
10. Historial de tiempos: ¿el tablero lo hace otro grupo o nosotros? ¿Se mide por estudio o promedio por transición? ¿Cuentan los fines de semana?
11. Factura (opcional): ¿qué datos fiscales pide? Hace falta CUIT y condición frente al IVA del laboratorio, razón social, punto de venta, y los datos fiscales del paciente (DNI o CUIL, condición frente al IVA). ¿Se factura el total o por cuota? ¿En USD o en pesos (el presupuesto está en USD y ARCA factura en pesos, con cotización)?

**Para la cátedra**
12. Decisión 2 (obras sociales: web propia del otro grupo o registro del administrativo) y decisión 3 (FedEx: consultamos o nos llaman). Sin esto no se cierran N7 ni el flujo de logística.
13. ¿Se aceptan los nuevos requerimientos como cambio de alcance, para actualizar la spec (sección 3) y poder defender el cambio el 7/12?
14. Si algún grupo no entrega contrato o clave a tiempo, ¿se acepta defender esa integración con simulador y contrato documentado?

**Para los otros grupos** (detalle en 2.2)
15. Grupo dueño de cada módulo y persona de contacto (hoy no figura en ningún doc).
16. Contrato, URL, clave y ambiente de prueba de MA3, MA6, MA7, MA9 y MA10.
17. Apigen: endpoints de variantes y de confirmación de diagnóstico (para C).

**Para el grupo (internas)**
18. ¿Quién toma lo transversal de la sección 5, y quién aprueba la transición nueva en el modelo de estados?
19. ¿Se cierran los issues #7 a #16 y #30, y se confirman las tareas 3.2 y 3.4 (PRs desde la cuenta `SantiagoC1`)?
20. ¿Quién abre la cuenta de prueba de Mercado Pago, y dónde se guardan sus credenciales (solo en el `.env` del servidor, nunca en el front ni en el repo)?
