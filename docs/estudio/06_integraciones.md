# 06. Integraciones

## En 1 minuto

Cada sistema que no es nuestro entra por un **adaptador** en `backend/app/integrations/`. Todos siguen el mismo patrón: una clase abstracta (el contrato), un `Simulador` (datos de ejemplo, sin red) y un `Real` (cliente HTTP). Una función `obtener_<modulo>()` mira `INTEGRACION_<MODULO>` en `core/config.py` y devuelve uno u otro; por defecto es `simulador`. Los servicios nunca saben cuál reciben. Si un módulo real falla, el backend responde 503 "El módulo externo '<x>' no está disponible" y no se pierde lo ya cargado (M10-RF3, `core/errors.py`, `InvalidIntegration`).

Cambiar de simulador a real: poner `INTEGRACION_<MODULO>=real` y completar sus variables (URL y clave) en el entorno del backend, y reiniciar. No hay cambios de código. **Excepciones:** ARCA y Ministerio de Salud no tienen cliente real (ver tabla).

## Tabla por `INTEGRACION_*`

Verificada contra `backend/app/integrations/*.py`, `backend/app/core/config.py` y `.env.example` (rama `develop`, `252e1fa`). "Cliente real" quiere decir que el adaptador está implementado y probado con HTTP simulado; no se probó en vivo contra el servicio de otro grupo (a confirmar con el grupo). La misma tabla, con más detalle de operación, está en `docs/Operacion_y_despliegue.md`.

| Módulo | ¿Cliente real? | Default en el código | Valor en `.env.example` | Cómo se activa | Credenciales | Límites conocidos |
|---|---|---|---|---|---|---|
| APIGen | Sí, completo | simulador | simulador | `INTEGRACION_APIGEN=real` | `APIGEN_URL`, `APIGEN_APIKEY` | Sin prueba en vivo |
| SNOMED | Sí | simulador | simulador | `INTEGRACION_SNOMED=real` | `SNOMED_URL`, `SNOMED_APIKEY` | `x-region` fija; mínimo de caracteres |
| CDSS | Sí | simulador | simulador | `INTEGRACION_CDSS=real` | `CDSS_URL`, `CDSS_APIKEY` | Una estrategia por grupo; primer pedido lento |
| Familiograma | Sí | simulador | simulador | `INTEGRACION_FAMILIOGRAMA=real` | `FAMILIOGRAMA_URL`, `FAMILIOGRAMA_APIKEY` | SVG, no PDF; regla de sospecha con checkbox |
| Cupones | Sí | simulador | simulador | `INTEGRACION_CUPONES=real` | `CUPONES_URL`, `CUPONES_APIKEY`, `CUPONES_GERENTE_ID` | El módulo admite un solo gerente por grupo; se mitiga con `CUPONES_GERENTE_ID` |
| Obras sociales | Sí | simulador | simulador | `INTEGRACION_OBRAS_SOCIALES=real` | `OBRAS_SOCIALES_URL`, `OBRAS_SOCIALES_APIKEY` | Escrituras sin reintento automático |
| Avisos | Sí | simulador | simulador | `INTEGRACION_AVISOS=real` | `AVISOS_URL`, `AVISOS_API_KEY` | Si cae, algunas altas pueden fallar (a confirmar) |
| Optimización de recorrido | Sí | simulador | simulador | `INTEGRACION_OPTIMIZACION_RECORRIDO=real` | `OPTIMIZACION_RECORRIDO_URL` | Lo usa el `logistics_worker` |
| FedEx | Sí | simulador | **real** | Ya `real` en la plantilla | `FEDEX_URL`, `FEDEX_USERNAME`, `FEDEX_PASSWORD` | `real` programa un retiro real. Solo opera en modo real y por consulta: con `simulador` responde 503 `fedex_real_integration_required` |
| Mercado Pago | Sí (prueba) | simulador | simulador | `INTEGRACION_MERCADOPAGO=real` | `MERCADOPAGO_ACCESS_TOKEN`, `MERCADOPAGO_USD_RATE`, etc. | Sin webhooks; tasa obligatoria con `real` |
| ARCA | **No** | simulador | simulador | No se puede | ninguna | Simulado: falta CUIT y certificado |
| Ministerio de Salud | **No** | simulador | simulador | No se puede | ninguna | Simulado por especificación; la simulación usada es `logistics/ministry.py` |
| Chatbot (`CHATBOT_INTEGRATION`) | Sí | simulador | simulador | `CHATBOT_INTEGRATION=real` | `CHATBOT_URL`, `CHATBOT_APIKEY`, `CHATBOT_TOKEN` | Se describe, no se modifica |

**Que FedEx sea `real` en la plantilla y `simulador` en el código no es un error que se deba corregir: se mantiene así por indicación del grupo** (el comentario de `.env.example` explica que `real` programa un retiro real y requiere credenciales). Lo que hay que saber es la consecuencia: si el entorno desplegado no define `INTEGRACION_FEDEX=real`, el flujo del lote a Corea responde 503. **A decidir (sin cambios):** las integraciones con cliente real cuya plantilla está en `simulador` figuran en la sección 2 de `docs/Operacion_y_despliegue.md`.

## Por módulo

### APIGen (genes y variantes)
- **Qué hace:** devuelve los genes de cada patología, el catálogo de patologías, el buscador de genes y, para bioinformática, variantes por gen, confirmación de diagnóstico y hallazgos secundarios.
- **Cuándo interviene:** al configurar patologías (`config_medica/service.py:25`), al dar de alta un estudio (`consulta_medica/service.py:245`, `:274`) y en el análisis (`bioinformatica/service.py:64`).
- **Simulador vs real:** `ApigenSimulador` (`apigen.py:109`) / `ApigenReal` (`apigen.py:196`, usa PostgREST de Supabase del otro grupo). Los `NotImplementedError` de `apigen.py:97,106` están en la clase abstracta, no en la real.
- **Límite:** no se probó contra el servicio vivo (a confirmar con el grupo).

### SNOMED (términos de síntomas)
- **Qué hace:** busca términos clínicos por texto; se pagina de nuestro lado. **Cuándo:** al cargar síntomas (`consulta_medica/service.py:38`).
- **Real:** `x-region` fija `us-east-1` (`snomed.py`, constante `REGION`). **Límite:** hay un mínimo de caracteres para buscar (commit "SNOMED minimum", #122).

### CDSS (apoyo al diagnóstico)
- **Qué hace:** a partir de los códigos de síntomas sugiere patologías según una de tres estrategias (`CdssStrategy`, `core/enums.py`). **Cuándo:** al armar el estudio (`consulta_medica/service.py:73`).
- **Límite:** la estrategia se fija antes de cada consulta, así que dos consultas simultáneas con estrategias distintas podrían pisarse (`docs/Informe_nuevos_requerimientos_GenLab.md`, MA4). El primer pedido del CDSS puede tardar unos 28 s en frío (comentario de `frontend/src/lib/api.ts:7`).

### Familiograma
- **Qué hace:** genera la imagen del árbol familiar. **Cuándo:** el médico lo construye en el alta (`familiograma/service.py:21`, `:198`).
- **Límite:** devuelve SVG, no el PDF que piden los escenarios, y no se guarda: se genera cada vez (`docs/AUDITORIA_ESCENARIOS.md`, escenario 8). Si el módulo cae, responde 503 y los familiares cargados se conservan.

### Cupones
- **Qué hace:** genera cupones de descuento, los asigna a médicos y los canjea.
- **Cuándo:** el gerente médico genera y asigna (`cupones/router.py`), el paciente lo aplica antes de pagar (`presupuesto_pago/paciente.py`).
- **Real:** el módulo vence solo los cupones a los 30 días; un paciente puede tener un solo cupón por grupo, aunque ya lo haya usado (`cupones.py`, encabezado).
- **Límite (verificado):** el módulo admite **un solo gerente médico por grupo**. Si otro gerente intenta operar, el módulo responde 403 y el adaptador lo traduce a `gerente_distinto` (`integrations/cupones.py`). **Mitigación (PR #147):** si `CUPONES_GERENTE_ID` está definido, se manda siempre ese gerente al módulo y así cualquier gerente de la plataforma puede operar (función `_gerente`).

### Obras sociales
- **Qué hace:** lista obras sociales, crea la solicitud de autorización y consulta la respuesta; admite demanda (reautorización).
- **Cuándo:** el paciente elige cobertura y el administrativo autoriza o rechaza (`presupuesto_pago/autorizacion.py`, `paciente.py`).
- **Límites (encabezado de `obras_sociales.py`):** las dos URL de simulación del módulo llevan un token que es el único secreto de esas llamadas, por eso se guardan y nunca se devuelven ni se loguean. Una escritura no se reintenta sola: tras un timeout se consulta primero. Errores como 413 (demanda demasiado grande) y 409 (solicitud ya resuelta) tienen códigos propios.

### Avisos
- **Qué hace:** manda mails y deja avisos dentro de la plataforma. **Cuándo:** casi todos los módulos avisan (registro, pago, turno, logística) vía `AvisosIntegracion` (`avisos/servicio.py:446`; workers `reminder_worker.py:76`).
- **Límite:** con `INTEGRACION_AVISOS=real`, si el aviso no sale, el alta de usuarios por el administrador se revierte (`acceso/service.py`, según `docs/Informe_nuevos_requerimientos_GenLab.md`, MA7; a confirmar si sigue igual).

### Optimización de recorrido
- **Qué hace:** ordena las paradas de la ruta diaria. **Cuándo:** `logistics_worker.py:73` (`optimizer=obtener_optimizacion_recorrido()`).
- El simulador devuelve las direcciones en el mismo orden (`optimizacion_recorrido.py:46`).

### FedEx
- **Qué hace:** programa el retiro del lote hacia Corea y consulta su estado.
- **Cuándo:** después de que el lote está autorizado por el Ministerio. El administrativo programa el retiro (`schedule_batch_pickup`, `logistics/router.py:154`, bajo el prefijo `/logistics`) y consulta el estado con otro endpoint (`refresh_batch_pickup`, `router.py:170`). **Es por consulta, no por aviso**: cuando FedEx informa `RETIRADO`, el backend llama a `confirm_fedex_collection` (`logistics/service.py:724`) y el lote pasa a `EnViajeACorea`.
- **Límite importante (verificado):** tanto programar (`schedule_fedex_pickup`, `logistics/service.py:581`, error en `:608`) como consultar (`refresh_fedex_pickup`, `:673`, comprobación en `:711`) exigen `FedexReal`. Con `INTEGRACION_FEDEX=simulador`, programar responde 503 con `code="fedex_real_integration_required"` y consultar falla con el error de seguimiento de FedEx (`fedex_tracking_error`). O sea, **sin FedEx real no se puede avanzar un lote hacia Corea por la interfaz**. El simulador (`fedex.py:41`) devuelve una URL de ejemplo y estado "Programado", pero el servicio no lo acepta. A confirmar con el grupo cómo se hace la demo.
- **Seguridad:** `INTEGRACION_FEDEX=real` programa un retiro real en FedEx; usarlo solo con autorización. Hay un `FedexUncertainPickupError` (`fedex.py:20`) para cuando no se sabe si el retiro quedó creado.

### Ministerio de Salud (simulado)
- **Qué hace:** autoriza el envío de un lote al exterior. **Cuándo:** cuando el lote está `Cerrado`, el administrativo lo autoriza (`logistics/router.py:184`, RPC `authorize_batch_atomic`).
- **Dónde está la simulación real:** `backend/app/modules/logistics/ministry.py` (genera el CSV de pacientes y un PDF de permiso). **No depende de `INTEGRACION_MINISTERIO_SALUD`.** El adaptador `integrations/ministerio_salud.py` solo lo usan los tests (`test_integraciones.py:17`, `test_pdf_brand_simulators.py:11`): es candidato a código muerto.

### Mercado Pago
- **Qué hace:** Checkout Pro: el paciente paga en el sitio de Mercado Pago y vuelve.
- **Cuándo:** pago particular (`presupuesto_pago/mercadopago.py`, endpoints en `router.py`).
- **Cuotas:** las maneja Mercado Pago (máximo `MERCADOPAGO_MAX_INSTALLMENTS`, 6 por defecto, `core/config.py`). La plataforma recibe un único pago aprobado, y las cuotas quedan en el registro financiero (`payments`). El descuento del cupón se aplica sobre el total antes de dividir (`docs/Recorrido_demo.md:150`).
- **Sin webhooks (verificado):** `integrations/mercadopago.py:3-5` lo dice: como el servidor de desarrollo no recibe avisos, la plataforma consulta el pago por su id cuando el paciente vuelve. Botón de respaldo "Ya pagué, consultar mi pago" (`frontend/src/lib/mercadopago.ts:116`).
- **`MERCADOPAGO_USD_RATE` obligatorio con real (verificado):** si falta, el backend no arranca (`core/config.py:86`). El presupuesto está en USD y el cobro en ARS.
- **Direcciones de retorno:** `auto_return` solo se pide con direcciones https públicas (`is_public_https`, `mercadopago.py:76`), por eso en local no vuelve solo (commit "Do not ask for auto_return on local back URLs").
- **Pago simulado:** se rechaza si Mercado Pago es real (commit #119; ver `backend/tests/test_pago_simulado.py`).
- **Ambiente:** de prueba (README: "ambiente de prueba").

### ARCA (factura electrónica)
- Solo simulada: emite comprobantes de ejemplo al confirmarse el pago (`facturacion/servicio.py`, router `facturacion/router.py:40,56`), idempotente por pago. La falla de ARCA no revierte el pago. Documentado en `docs/ARCA_SIMULADO.md`.

### Bioinformática
- No es un adaptador externo: es el módulo propio `modules/bioinformatica/` (datos crudos, análisis, variantes, resultado y reanálisis), que usa APIGen. `mock_service.py` y `mock_reanalysis.py` siguen en el árbol (ver la lista de código muerto de la etapa 2).

### Chatbot
- **Qué hace:** responde preguntas del paciente. El vigente es la **Edge Function de Supabase** `supabase/functions/chat` (contrato 2.0, `docs/Contrato_API_Chatbot.md`). Nuestro backend reenvía las consultas con `CHATBOT_INTEGRATION=real` y las claves `CHATBOT_URL`, `CHATBOT_APIKEY`, `CHATBOT_TOKEN`, que nunca van al frontend (`core/config.py`, comentario).
- **Cuándo:** el paciente abre el popup (`frontend/src/components/ChatbotPopup.tsx`), que llama al backend (`POST /chatbot/messages`, `modules/chatbot/router.py:13` y `:18`).
- Con `simulador` (por defecto) responde con datos de ejemplo. Si fallan los modelos de lenguaje, la Edge Function responde con reglas (README). El FastAPI de `chatbot/` (1.0) sigue en el repo pero ya no es el contrato vigente.
- Por indicación del equipo, en estos documentos solo se describe; no se modifica.

## Cómo se cambia (receta)

1. Pedir al grupo dueño la URL y la clave.
2. Cargarlas en el entorno del backend (Render: variables de entorno; local: `.env`).
3. Poner `INTEGRACION_<MODULO>=real`.
4. Reiniciar el backend y probar la pantalla del módulo.
5. Verificar que `/health` responde `ok` y que no hay 503 de ese módulo.

## No verificado

- Ningún servicio de otro grupo fue probado en vivo. Los clientes reales están probados con HTTP simulado (`backend/tests/test_real_integrations.py`, `test_cupones_real.py`, `test_obras_sociales_real.py`, `test_avisos_real.py`).
- Las líneas de `avisos/servicio.py:446` y de `acceso/service.py` (reversión del alta ante falla de Avisos) vienen de otra lectura y del informe del 26/11; a confirmar.

## Nota: el tablero de BI no es una integración

`tablero-vue/` y el warehouse `dw` son parte de nuestro sistema, no un módulo de otro grupo: no hay variable `INTEGRACION_*`, ni simulador ni cliente real. Lo único que se configura es `VITE_API_URL` del tablero (`tablero-vue/.env.example`) y el CORS del backend. Lee Supabase con la service role (`tablero_bi/repository.py:17-19`). Ver `docs/estudio/12_tablero_bi.md`.
