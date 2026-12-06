# Casos de prueba de caja negra (parte B)

Casos de prueba de los módulos propios: **presupuesto, cobertura por obra social, pago (simulador y Mercado Pago de prueba), cupones de descuento, turnos de extracción, muestra de sangre y remuestreo**. Se escriben desde los requerimientos (`Especificacion_requerimientos_GenLab.md`) y los escenarios, sin mirar el código. Vocabulario del LEL.

## 1. Cómo leer este documento

**Técnicas.** Clases de equivalencia (una prueba por clase válida y por clase inválida) y valores límite (el valor justo antes, en y justo después del borde). Cada caso dice en su nombre qué clase o qué borde cubre.

**Columna «Estado»:**

| Valor | Significa |
|---|---|
| **Automatizado** `archivo` | Hay un test automático del backend que lo cubre y pasa (se corre con `pytest`). El archivo está en `backend/tests/`. |
| **Automatizado (base)** `archivo` | Igual, pero contra los repositorios de Supabase con el cliente falso (`FakeSupabase`). |
| **Manual** | Se prueba a mano, con la aplicación levantada y los datos de `make seed` (ver `Recorrido_demo.md`). Está pendiente de ejecutar: no se registró un resultado. |
| **Auto + manual** | Hay test del comportamiento, pero conviene verlo también en pantalla. |
| **Manual (módulo real)** | Se prueba a mano contra el módulo real del otro grupo (secciones 11 y 12). Lo que se puede simular, como el mapeo de cada código de error, tiene además un test automático con httpx simulado, que no necesita red ni clave. |

**Entorno de los casos manuales.** Backend y frontend levantados (`make up`), `DEV_AUTH=false`, datos de `make seed`, `INTEGRACION_MERCADOPAGO=simulador` salvo que el caso diga «real». Roles: paciente (Joel Martínez), administrativo del laboratorio, gerente médico, médico tratante; se ingresa con la cuenta de cada rol (no hay selector de rol). Los estudios se nombran por paciente y orden, como en el recorrido.

**Convenciones de los datos.** Presupuesto del estudio de Joel: 8 genes, USD 590. «Hoy» es la fecha del reloj del servidor. Los códigos de error son los campos `code` de la respuesta.

## 2. Presupuesto (M4-RF1, RF2)

| ID | Nombre | Req. | Precondiciones | Datos | Pasos | Resultado esperado | Estado |
|---|---|---|---|---|---|---|---|
| PR-01 | Bandeja con estudios Creados sin presupuesto | M4-RF1 | Hay estudios Creados con y sin presupuesto | Seed | Ingresar como administrativo y abrir «Emitir el presupuesto» | La bandeja lista solo los estudios Creados sin presupuesto (1.º estudio de Joel), con paciente y cantidad de genes | Automatizado `test_presupuesto.py` |
| PR-02 | Importe con 5 genes (límite, 1.ª clase) | M4-RF1 | Estudio con 5 genes | 5 genes | Abrir el detalle del estudio | Importe USD 500 (extracción y turno incluidos) | Automatizado `test_tarifa.py` |
| PR-03 | Importe con 6 genes (límite, 2.ª clase) | M4-RF1 | Estudio con 6 genes | 6 genes | Abrir el detalle | Importe USD 530 (500 + 1 gen adicional de 30) | Automatizado `test_tarifa.py` |
| PR-04 | Importe con 1 gen y con 0 genes (extremo inferior) | M4-RF1 | — | 1 gen; 0 genes | Calcular el importe | USD 500 en ambos casos | Automatizado `test_tarifa.py` |
| PR-05 | Importe con muchos genes | M4-RF1 | Estudio con 8 genes (Joel) y otro con 10 | 8 genes; 10 genes | Abrir el detalle | USD 590 y USD 650 | Auto + manual `test_tarifa.py` |
| PR-06 | Cantidad negativa de genes | M4-RF1 | — | −1 genes | Calcular el importe | Se rechaza (error de valor) | Automatizado `test_tarifa.py` |
| PR-07 | Emitir el presupuesto avisa al paciente | M4-RF1, RF2 | 1.º estudio de Joel sin presupuesto | — | Emitir desde el detalle | Presupuesto de USD 590 publicado; el paciente recibe un aviso; el estudio sale de la bandeja y sigue Creado | Automatizado `test_presupuesto.py`; manual en el recorrido |
| PR-08 | No se emite dos veces | M4-RF1 | Estudio con presupuesto emitido | — | Intentar emitir de nuevo | Error: el estudio ya tiene el presupuesto emitido; no cambia nada | Automatizado `test_presupuesto.py` |
| PR-09 | El importe no se puede editar | M4-RF1 | Detalle abierto | Importe distinto en el pedido | Enviar un importe propio al emitir | Se ignora: se emite el de la tarifa | Automatizado `test_presupuesto.py` |
| PR-10 | Estudio inexistente | M4-RF1 | — | Estudio 99999 | Pedir el detalle | 404 | Automatizado `test_presupuesto.py` |
| PR-11 | Solo el administrativo emite (clase de roles inválida) | M4-RF1 | — | Sesión de médico; de paciente | Pedir la bandeja y emitir | 403 | Automatizado `test_presupuesto.py` (médico); manual (paciente) |
| PR-12 | El presupuesto queda guardado en la base | M4-RF1 | Seed cargado | — | Emitir el presupuesto, reiniciar el backend y volver a abrir el estudio | El presupuesto sigue emitido (USD 590) | Automatizado (base) `test_repositorio_estudios_supabase.py`; manual |

## 3. Cobertura por obra social (M4-RF3, RF4, RF7, RF8, RF9)

| ID | Nombre | Req. | Precondiciones | Datos | Pasos | Resultado esperado | Estado |
|---|---|---|---|---|---|---|---|
| CO-01 | Lista de obras sociales con su cobertura | M4-RF3 | Sesión de paciente | — | Abrir «Elegir la cobertura por obra social» | Se muestra la lista con el porcentaje de cobertura de cada una | Automatizado `test_cobertura.py` |
| CO-02 | Elegir una obra social de la lista | M4-RF3 | Estudio Creado con presupuesto | Obra social de la lista | Elegir la cobertura | El estudio queda a la espera de la autorización (sigue Creado) | Automatizado `test_cobertura.py` |
| CO-03 | Obra social que no figura en la lista | M4-RF4 | Estudio Creado con presupuesto | Obra social «Inexistente» | Elegirla | Error `obra_social_no_listada`; solo queda el pago particular | Automatizado `test_cobertura.py` |
| CO-04 | Elegir cobertura sin presupuesto | M4-RF3 | Estudio Creado sin presupuesto | — | Elegir una obra social | Error: el estudio todavía no tiene el presupuesto | Automatizado `test_cobertura.py` |
| CO-05 | Elegir la cobertura dos veces | M4-RF3 | Cobertura ya elegida | — | Elegir otra | Error `cobertura_ya_elegida` | Automatizado `test_cobertura.py` |
| CO-06 | El estudio de otro paciente | M4-RF3 | Dos pacientes | Estudio del otro | Elegir cobertura sobre el estudio ajeno | 404, igual que un estudio inexistente | Automatizado `test_cobertura.py` |
| CO-07 | El módulo de obras sociales no responde | M4-RF3 | Integración caída | — | Elegir la cobertura | Se informa el error de la integración; no se guarda la cobertura | Automatizado `test_cobertura.py` |
| CO-08 | Autorizar: el estudio pasa a Autorizado | M4-RF7, RF9 | 1.º estudio de Lucía con cobertura pendiente | Resultado «Autorizado» | Registrar la autorización | Estudio Autorizado; se asienta la operación en el registro financiero; el paciente recibe un aviso | Automatizado `test_autorizacion.py`; manual en el recorrido |
| CO-09 | Rechazar con motivo | M4-RF7 | Cobertura pendiente | Resultado «Rechazado», motivo «No cubre el estudio» | Registrar el rechazo | Estudio Rechazado; se guarda el motivo; aviso al paciente | Automatizado `test_autorizacion.py` |
| CO-23 | La respuesta de la obra social no viene preseleccionada | M4-RF7 | Estudio con cobertura pendiente | — | Abrir «Registrar la autorización de la obra social» y elegir el estudio | Ni «Autorizado» ni «Rechazado» están marcados; «Registrar la respuesta» está deshabilitado y dice por qué | Automatizado `AutorizacionesPantalla.test.tsx` |
| CO-24 | Registrar la respuesta pide confirmación | M4-RF7 | Idem | Autorizado; Rechazado con motivo | Registrar la respuesta | Se abre un diálogo que dice qué pasa; «Cancelar» no registra nada y conserva el formulario; confirmar registra una sola vez | Automatizado `AutorizacionesPantalla.test.tsx` |
| CO-10 | Rechazar sin motivo (inválida) | M4-RF7 | Cobertura pendiente | Motivo vacío y de solo espacios | Registrar el rechazo | 422: el rechazo exige el motivo; el estudio no cambia | Automatizado `test_autorizacion.py` |
| CO-11 | Resultado distinto de Autorizado o Rechazado | M4-RF7 | Cobertura pendiente | Resultado «Pendiente» | Registrar | 422 | Automatizado `test_autorizacion.py` |
| CO-12 | Responder dos veces o sin cobertura | M4-RF7 | Estudio ya respondido; estudio sin cobertura | — | Registrar otra respuesta | Error `sin_autorizacion_pendiente` | Automatizado `test_autorizacion.py` |
| CO-13 | El estudio no avanza hasta que haya respuesta | M4-RF7 | Cobertura elegida | — | Consultar el estado antes de la respuesta | Sigue Creado | Automatizado `test_autorizacion.py` |
| CO-14 | Un estudio Autorizado no admite pago particular | M4-RF9 | Estudio Autorizado | — | Intentar pagar | Error `estudio_ya_pago` («Autorizado se considera autorizado y pagado») | Automatizado `test_pago.py` |
| CO-15 | Con cobertura en curso no hay pago particular | M4-RF3 | Cobertura elegida, sin respuesta | — | Intentar pagar | Error `cobertura_en_curso` | Automatizado `test_pago.py` |
| CO-16 | Demanda en PDF válido | M4-RF8 | Estudio Rechazado (2.º de Lucía) | PDF de menos de 5 MB | Adjuntar la demanda | Se asocia al estudio; se avisa al administrativo | Automatizado `test_demanda.py` |
| CO-17 | Demanda que no es PDF | M4-RF8 | Estudio Rechazado | Archivo `.txt` o un PDF renombrado | Adjuntar | Error `archivo_no_pdf` (se mira el contenido, no el nombre) | Automatizado `test_demanda.py` |
| CO-18 | Demanda vacía y demasiado grande (bordes del tamaño) | M4-RF8 | Estudio Rechazado | 0 bytes; PDF de 5 MB; PDF de 5 MB + 1 byte | Adjuntar cada uno | 0 bytes: error; 5 MB: se acepta; más de 5 MB: 413 | Automatizado `test_demanda.py` (vacío y mayor al tope); manual (justo 5 MB) |
| CO-19 | Demanda sobre un estudio que no está Rechazado | M4-RF8 | Estudio Creado | PDF | Adjuntar | Error `estudio_no_rechazado` | Automatizado `test_demanda.py` |
| CO-20 | Segunda demanda mientras la primera se revisa | M4-RF8 | Demanda ya enviada | PDF | Adjuntar otro | Error `demanda_ya_enviada` | Automatizado `test_demanda.py` |
| CO-21 | Solo el administrativo responde y solo el paciente adjunta | M4-RF7, RF8 | — | Roles cruzados | Llamar a cada endpoint con el rol equivocado | 403 | Automatizado `test_autorizacion.py`, `test_demanda.py` |
| CO-22 | La respuesta queda guardada en la base | M4-RF7 | Seed | — | Autorizar el estudio de Lucía y reiniciar el backend | Sigue Autorizado, con su asiento y su historial | Automatizado (base) `test_repositorio_estudios_supabase.py`; manual |

## 4. Pago particular simulado (M4-RF5, RF9)

Solo existe con `INTEGRACION_MERCADOPAGO=simulador`. Con `real` no se ofrece en pantalla y el endpoint responde 409 (PA-12 a PA-14).

| ID | Nombre | Req. | Precondiciones | Datos | Pasos | Resultado esperado | Estado |
|---|---|---|---|---|---|---|---|
| PA-01 | Pagar con tarjeta de crédito | M4-RF5 | Estudio Creado con presupuesto, sin cobertura | Método `tarjeta_credito` | Pagar el estudio | Se asienta el pago en el registro financiero; el estudio pasa a Pagado; aviso al paciente | Automatizado `test_pago.py` |
| PA-02 | Métodos válidos (clase válida) | M4-RF5 | Estudio pagable | `tarjeta_debito`; `transferencia` | Pagar con cada uno | Ambos se aceptan y se asientan con ese método | Manual (los tests automáticos pagan con `tarjeta_credito`) |
| PA-03 | Método fuera de los ofrecidos (clase inválida) | M4-RF5 | Estudio pagable | Método «efectivo» | Pagar | 422; no se registra nada | Automatizado `test_pago.py` |
| PA-04 | Si el paciente no paga no se registra nada | M4-RF5 | Estudio pagable | — | Abrir la pantalla y salir | Estudio Creado, sin asiento | Automatizado `test_pago.py` |
| PA-05 | No se paga dos veces | M4-RF5 | Estudio Pagado | — | Pagar de nuevo | Error `estudio_ya_pago` | Automatizado `test_pago.py` |
| PA-06 | No se paga sin presupuesto | M4-RF5 | Estudio sin presupuesto | — | Pagar | Error: no tiene el presupuesto emitido | Automatizado `test_pago.py` |
| PA-07 | Estudio ajeno | M4-RF5 | Dos pacientes | — | Pagar el estudio del otro | 404 | Automatizado `test_pago.py` |
| PA-08 | Si falla el aviso el pago queda asentado | M4-RF5 | Integración de avisos caída | — | Pagar | El pago queda asentado y el estudio Pagado; solo el aviso no sale | Automatizado `test_pago.py` |
| PA-09 | El administrativo ve el registro financiero | M4-RF5 | Pagos asentados | — | Pedir el registro financiero como administrativo | Lista de asientos, del más reciente al más antiguo | Automatizado `test_pago.py` |
| PA-10 | Solo el paciente paga | M4-RF5 | — | Sesión de administrativo | Pagar | 403 | Automatizado `test_pago.py` |
| PA-11 | El pago y el cambio de estado quedan en la base con su historial | M4-RF5 | Seed (2.º estudio de Sofía) | — | Mirar el estudio y su historial | Pagado, con el asiento y el cambio de estado registrado por quién lo hizo | Automatizado (base) `test_repositorio_estudios_supabase.py`; manual |
| PA-12 | Con Mercado Pago real no se ofrece el pago simulado | M4-RF5 | `INTEGRACION_MERCADOPAGO=real`; estudio Creado con presupuesto | — | Abrir «Pagar el estudio» | No hay método de pago ni botón «Pagar USD»; se puede aplicar el cupón y hay un enlace a «Pagar con Mercado Pago» | Automatizado `test_pago_simulado.py`, `PagoPantalla.test.tsx`; manual |
| PA-13 | Con Mercado Pago real el endpoint simulado se rechaza | M4-RF5 | Idem | — | Llamar directamente a `POST /presupuesto_pago/mis-estudios/{id}/pago` como paciente | 409 `pago_simulado_no_disponible` con mensaje amable; sin asiento y el estudio sigue Creado | Automatizado `test_pago_simulado.py`; manual |
| PA-14 | Con Mercado Pago real un cupón del 100 % cierra el estudio | M4-RF5, RF6 | Idem, cupón del 100 % aplicado | — | Clic en «Confirmar el estudio sin costo» | Importe 0; el estudio pasa a Pagado | Automatizado `test_pago_simulado.py`, `PagoPantalla.test.tsx` |

## 5. Pago con Mercado Pago (M4-RF5 nuevo) — simulador y ambiente de prueba

La plataforma recibe **un único pago aprobado** y guarda cuántas cuotas eligió el paciente, el valor de cada cuota y el id del pago. Las cuotas las maneja Mercado Pago: no hay estado por cuota.

| ID | Nombre | Req. | Precondiciones | Datos | Pasos | Resultado esperado | Estado |
|---|---|---|---|---|---|---|---|
| MP-01 | Condiciones del cobro sin crear nada | M4-RF5 | Estudio Creado con presupuesto de USD 590 | — | Abrir «Pagar con Mercado Pago» | Se muestra el importe, la moneda, las cuotas máximas y que se paga en Mercado Pago; no se crea ningún cobro | Automatizado `test_pago_mercadopago.py` |
| MP-02 | Crear el cobro (simulador) | M4-RF5 | Idem, modo `simulador` | — | Clic en «Pagar con Mercado Pago» | Se obtiene la dirección del cobro y la referencia del estudio; se vuelve a la plataforma | Automatizado `test_pago_mercadopago.py`; manual |
| MP-03 | Pago aprobado en 3 cuotas | M4-RF5 | Cobro creado | Pago aprobado, 3 cuotas, `installment_amount` = 1/3 del total | Volver del pago (o «Ya pagué») | El estudio pasa a Pagado; el asiento guarda `installments = 3`, el valor de la cuota y `mp_payment_id`; aviso al paciente | Automatizado `test_pago_mercadopago.py`, `test_pago_mercadopago_supabase.py` |
| MP-04 | Aprobado sin valor de cuota | M4-RF5 | Cobro creado | `installment_amount` vacío, 3 cuotas | Confirmar | El valor de la cuota es el importe dividido las cuotas, redondeado a centavos | Automatizado `test_pago_mercadopago.py` |
| MP-05 | Pago pendiente | M4-RF5 | Cobro creado | Estado `pending` / `in_process` | Confirmar | No se registra nada como pagado; el estudio sigue Creado | Automatizado `test_pago_mercadopago.py` |
| MP-06 | Pendiente que después se aprueba | M4-RF5 | MP-05 hecho | Mismo pago ahora `approved` | Consultar de nuevo | Recién ahí se registra y el estudio pasa a Pagado | Automatizado `test_pago_mercadopago.py` |
| MP-07 | Pago rechazado, se puede reintentar | M4-RF5 | Cobro creado | Estado `rejected` | Confirmar y volver a pagar | Nada registrado; el estudio sigue Creado y el paciente puede pagar otra vez | Automatizado `test_pago_mercadopago.py` |
| MP-08 | Confirmar dos veces el mismo pago (idempotencia) | M4-RF5 | Pago ya registrado | Mismo `payment_id` | Recargar el resultado; usar «Ya pagué» otra vez | No se repite el asiento ni el aviso | Automatizado `test_pago_mercadopago.py`; manual |
| MP-09 | Dos confirmaciones a la vez | M4-RF5 | Pago aprobado sin registrar | Dos pedidos simultáneos | Confirmar en dos pestañas | Queda un solo pago registrado | Automatizado `test_pago_mercadopago.py`, `test_pago_mercadopago_supabase.py` |
| MP-10 | El monto del pago no coincide | M4-RF5 | Cobro de USD 590 | Pago aprobado por otro monto (clase inválida) | Confirmar | Error `monto_no_coincide`; no se registra | Automatizado `test_pago_mercadopago.py` |
| MP-11 | Moneda distinta de la del cobro | M4-RF5 | Cobro en ARS | Pago aprobado en otra moneda | Confirmar | No se registra | Automatizado `test_pago_mercadopago.py` |
| MP-12 | Pago de un estudio ajeno | M4-RF5 | Dos pacientes | Pago con la referencia del estudio del otro | Confirmar | 404, igual que un estudio inexistente | Automatizado `test_pago_mercadopago.py` |
| MP-13 | Referencia de otro sistema | M4-RF5 | — | `external_reference` ajena | Confirmar | Error `referencia_invalida` | Automatizado `test_pago_mercadopago.py` |
| MP-14 | Pago que Mercado Pago no tiene | M4-RF5 | — | `payment_id` inexistente | Confirmar | 404 `pago_inexistente` | Automatizado `test_pago_mercadopago.py` |
| MP-15 | Identificador con forma inválida | M4-RF5 | — | `payment_id` con letras o símbolos | Confirmar | 422 | Automatizado `test_pago_mercadopago.py` |
| MP-16 | Mercado Pago no responde | M4-RF5 | Integración caída | — | Crear el cobro y confirmar | Error de integración; no se crea ni se registra nada; el estudio no cambia | Automatizado `test_pago_mercadopago.py` |
| MP-17 | «Ya pagué» encuentra el pago | M4-RF5 | Pago aprobado en Mercado Pago, el paciente no volvió | — | Clic en «Ya pagué, consultar mi pago» | Se busca por la referencia del estudio y se registra igual que al volver | Automatizado `test_pago_mercadopago.py`; manual |
| MP-18 | «Ya pagué» sin pago todavía | M4-RF5 | Aún no se pagó | — | Clic en «Ya pagué» | Resultado `sin_pago`, sin error; el estudio sigue igual | Automatizado `test_pago_mercadopago.py` |
| MP-19 | «Ya pagué» usa el pago más reciente | M4-RF5 | Varios pagos del estudio | — | Consultar | Se toma el más reciente | Automatizado `test_pago_mercadopago.py` |
| MP-20 | Estudio que ya no se puede pagar | M4-RF5 | Estudio Pagado, Autorizado, sin presupuesto o con cobertura | — | Pedir las condiciones y crear el cobro | Se rechaza; no hay cobro | Automatizado `test_pago_mercadopago.py` |
| MP-21 | Pago aprobado de un estudio ya pagado | M4-RF5 | Estudio Pagado | Otro pago aprobado | Confirmar | No se registra de nuevo | Automatizado `test_pago_mercadopago.py` |
| MP-22 | Solo el paciente paga | M4-RF5 | — | Sesión de administrativo, de médico, de gerente médico | Llamar a los endpoints | 403 | Automatizado `test_pago_mercadopago.py` |
| MP-23 | El registro financiero muestra las cuotas | M4-RF5 | Pago aprobado en 3 cuotas | — | Pedir el registro financiero | El asiento trae cuotas, valor de la cuota y `mp_payment_id` | Automatizado `test_pago_mercadopago.py`, `test_pago_mercadopago_supabase.py` |
| MP-24 | El token de Mercado Pago no se expone | M4-RF5 | Cliente real con token falso | — | Hacer un pedido y mirar encabezados, cuerpo, URL y logs | El token viaja solo en el encabezado `Authorization`; no aparece en el cuerpo, la URL ni los mensajes de error | Automatizado `test_mercadopago_cliente.py` |
| MP-25 | Pago real aprobado en 3 cuotas | M4-RF5 | `INTEGRACION_MERCADOPAGO=real` con el token de prueba; estudio de Joel con presupuesto | Tarjeta de prueba con titular `APRO`, 3 cuotas | Pagar en el checkout y volver | Estudio Pagado; asiento con 3 cuotas y el id del pago real | Manual |
| MP-26 | Pago real rechazado | M4-RF5 | Idem | Tarjeta de prueba con titular `OTHE` | Pagar | Pago rechazado; el estudio sigue Creado; se puede reintentar | Manual |
| MP-27 | Cuotas en los bordes (1 cuota y el máximo configurado) | M4-RF5 | Modo real | 1 cuota; 6 cuotas (máximo de `MERCADOPAGO_MAX_INSTALLMENTS`) | Pagar con cada una | Se registra el plan elegido (1 y 6) y un único pago | Manual |
| MP-28 | Vuelta sin identificador de pago | M4-RF5 | Modo real, entorno local (la vuelta no es https pública) | — | Pagar y volver con el botón de Mercado Pago | La plataforma no sabe qué pago es; «Ya pagué» lo encuentra y lo registra | Manual |
| MP-33 | Pago aprobado: acción principal | M4-RF5 | Pago aprobado | — | Volver del pago | Hay un botón principal «Sacar turno de extracción» que lleva a la pantalla del turno; ya no es un enlace dentro del aviso | Automatizado `PagoResultadoPantalla.test.tsx` |
| MP-34 | Pago rechazado: reintentar va directo al checkout | M4-RF5 | Pago rechazado | — | Clic en «Reintentar el pago» (al volver de Mercado Pago y en «Ya pagué») | Se crea el cobro y se abre el checkout sin otro clic; no queda un segundo botón principal «Pagar con Mercado Pago»; si falla, se muestra el error | Automatizado `PagoResultadoPantalla.test.tsx`, `PagoMercadoPagoPantalla.test.tsx` |
| MP-35 | Vuelta sin identificador de pago | M4-RF5 | Mercado Pago vuelve sin `payment_id` | — | Abrir la pantalla de resultado | Dice «No recibimos el pago. Si pagaste, consultá tu pago» (no afirma que no se cobró); «Ya pagué, consultar mi pago» hace la misma consulta que la pantalla de pago, usando `external_reference` o el único estudio pagable | Automatizado `PagoResultadoPantalla.test.tsx` |
| MP-29 | El pago queda en la base | M4-RF5 | Seed (1.º estudio de Martín) | — | Consultar el registro financiero | Pago `mercadopago_credit_card`, 3 cuotas, cupón del 10 % y `SEED-MP-…`; estudio Pagado | Automatizado (base) `test_pago_mercadopago_supabase.py`; `test_seed.py`; manual |
| MP-30 | Importe en pesos antes de pagar | M4-RF5 | Estudio Creado de USD 500, `MERCADOPAGO_USD_RATE` = 1000 | — | Abrir «Pagar con Mercado Pago» y «Pagar el estudio» | Se ve USD 500 y su equivalente ARS 500.000,00 (formato es-AR), la nota de que Mercado Pago puede sumar financiación en cuotas y, con cupón, el importe original tachado y el descuento | Automatizado `test_importes_ars.py`, `PagoMercadoPagoPantalla.test.tsx`, `PagoPantalla.test.tsx`; manual |
| MP-31 | Total pagado en 1 cuota y en 6 cuotas | M4-RF5 | Idem, pago aprobado | 1 cuota de 500.000,00; 6 cuotas de 110.116,67 | Confirmar el pago | `importe_ars` = 500.000,00 y `total_pagado_ars` = 500.000,00 en 1 cuota; en 6 cuotas `total_pagado_ars` = 660.700,02 (cuotas × valor). «Tu plan de pago» y «Estudios pagados» lo muestran | Automatizado `test_importes_ars.py`, `PagoResultadoPantalla.test.tsx`, `PagoPantalla.test.tsx` |
| MP-32 | Importe en pesos con cupón | M4-RF5, RF6 | Idem, cupón del 20 % aplicado | — | Ver las condiciones y pagar | `importe_ars` = 400.000,00 (USD 400 × 1000); `importe_original_ars` = 500.000,00 | Automatizado `test_importes_ars.py` |

## 6. Cupones de descuento (M4-RF6, M5-RF1 a RF5)

| ID | Nombre | Req. | Precondiciones | Datos | Pasos | Resultado esperado | Estado |
|---|---|---|---|---|---|---|---|
| CU-01 | Generar cupones con datos válidos | M5-RF1 | Sesión de gerente médico | Descuento 20, cantidad 3 | Generar | 3 cupones Vigentes con código distinto, PDF y QR | Automatizado `test_cupones_generar.py` |
| CU-02 | Borde del descuento | M5-RF1 | Gerente médico | Descuento 0 y 101 (inválidos); 1 y 100 (válidos) | Generar con cada valor | 0 y 101: 422; 1 y 100: se generan | Automatizado `test_cupones_generar.py` (0 y 101); manual (1 y 100) |
| CU-03 | Borde de la cantidad | M5-RF1 | Gerente médico | Cantidad 0 y 101 (inválidas); 1 y 100 (válidas) | Generar | 0 y 101: 422; 1 y 100: se generan | Automatizado `test_cupones_generar.py` (0 y 101); manual (1 y 100) |
| CU-04 | Dos generaciones no repiten códigos | M5-RF1 | — | — | Generar dos veces | Los códigos son todos distintos | Automatizado `test_cupones_generar.py` |
| CU-05 | El módulo de cupones rechaza o no responde | M5-RF5 | Integración rechazando; integración caída | — | Generar | Se informa el error y no se muestran cupones nuevos | Automatizado `test_cupones_generar.py` |
| CU-06 | Asignar cupones Vigentes a un médico | M5-RF2 | Gerente médico; médico encontrado por nombre o matrícula | 1 o más códigos Vigentes | Asignar | El médico recibe un aviso | Automatizado `test_cupones_medico.py` |
| CU-07 | Cupón ya asignado o no Vigente | M5-RF2 | — | Cupón ya asignado; cupón Usado | Asignar | Se rechaza; si hay varios, no se asigna ninguno | Automatizado `test_cupones_medico.py` |
| CU-08 | Lista vacía o códigos repetidos | M5-RF2 | — | `[]`; el mismo código dos veces | Asignar | 422 | Automatizado `test_cupones_medico.py` |
| CU-09 | El médico asigna un cupón a su paciente | M5-RF3 | Médico con cupones disponibles | Un paciente suyo | Asignar | Se descuenta de los disponibles y se publica en la vista del paciente | Automatizado `test_cupones_paciente.py` |
| CU-10 | Sin cupones la asignación se rechaza | M5-RF4 | Médico sin cupones | — | Asignar | Error `sin_cupones` | Automatizado `test_cupones_paciente.py` |
| CU-11 | Solo a sus propios pacientes y solo cupones que tiene | M5-RF3 | — | Paciente de otro médico; cupón de otro | Asignar | Se rechaza | Automatizado `test_cupones_paciente.py` |
| CU-12 | Aplicar un cupón Vigente | M4-RF6 | Estudio Creado con presupuesto USD 590 (2.º de Joel); cupón CUP-0901 (20 %) | Código `CUP-0901` | Aplicar en «Pagar el estudio» | El sistema consulta al módulo de cupones y muestra el nuevo importe: USD 472 | Automatizado `test_pago_cupon.py`; manual en el recorrido |
| CU-13 | Descuento mínimo (1 %) y máximo (100 %) | M4-RF6 | Estudio de USD 590 | Cupones del 1 % y del 100 % | Aplicar cada uno | 1 %: USD 584; 100 %: USD 0 y el pago queda en cero | Automatizado `test_pago_cupon.py` (100 %); manual (1 %) |
| CU-14 | Redondeo del importe | M4-RF6 | — | USD 590 con 15 %; USD 500 con 20 % | Aplicar | USD 502 (501,50 se redondea hacia arriba) y USD 400 | Automatizado `test_pago_cupon.py` (500 con 20 %, 590 con 20 %); manual (15 %) |
| CU-15 | Adjuntar el PDF del cupón | M4-RF6 | Cupón con su PDF | PDF generado por la plataforma | Adjuntar | Se lee el código y se aplica | Automatizado `test_pago_cupon.py` |
| CU-16 | PDF sin código y archivo que no es PDF | M4-RF6 | — | PDF sin código; archivo de texto | Adjuntar | Error `cupon_sin_codigo`; error `archivo_no_pdf` | Automatizado `test_pago_cupon.py` |
| CU-17 | Cupón inexistente | M4-RF6 | — | Código `CUP-9999` | Aplicar | No se aplica; se mantiene el importe | Automatizado `test_pago_cupon.py` |
| CU-18 | Cupón asignado a otro paciente | M4-RF6 | Cupón de otro paciente | — | Aplicar | Error `cupon_de_otro_paciente` | Automatizado `test_pago_cupon.py` |
| CU-19 | Cupón que no está Vigente | M4-RF6 | Cupón Usado (CUP-0902) o Vencido | — | Aplicar | Se muestra el motivo (su estado) y se mantiene el importe original | Automatizado `test_pago_cupon.py` |
| CU-20 | El módulo de cupones no responde | M4-RF6 | Integración caída | — | Aplicar | Error de integración; no se aplica | Automatizado `test_pago_cupon.py` |
| CU-21 | Pagar con cupón cobra el nuevo importe e informa el uso | M4-RF6 | Cupón aplicado | — | Pagar | Se cobra el importe con descuento; se informa el uso al módulo de cupones; el cupón queda Usado | Automatizado `test_pago_cupon.py` |
| CU-22 | Si no se puede informar el uso, no se registra el pago | M4-RF6 | Módulo de cupones caído al pagar | — | Pagar | Error de integración; el estudio sigue Creado y sin asiento | Automatizado `test_pago_cupon.py` |
| CU-23 | El cupón se usó antes de pagar | M4-RF6 | Cupón aplicado y luego usado en otro lado | — | Pagar | Se rechaza por no estar Vigente y se mantiene el importe original | Automatizado `test_pago_cupon.py` |
| CU-24 | Quitar el cupón vuelve al importe original | M4-RF6 | Cupón aplicado | — | Quitar el cupón | USD 590 | Automatizado `test_pago_cupon.py` |
| CU-25 | **Cupón antes de dividir en cuotas** | M4-RF5, RF6 | Estudio de USD 590; cupón del 20 %; Mercado Pago | Cupón `CUP-0901`; 3 cuotas | Aplicar el cupón y recién después pagar con Mercado Pago | El cobro es de USD 472 (en la moneda del cobro); cada cuota es un tercio de ese total, no de USD 590 | Automatizado `test_pago_mercadopago.py`; manual |
| CU-26 | El monto del pago debe coincidir con el del cupón | M4-RF5, RF6 | Cupón aplicado | Pago aprobado por el importe sin descuento | Confirmar | Error `monto_no_coincide`; no se registra | Automatizado `test_pago_mercadopago.py` |
| CU-27 | Pago con cupón por Mercado Pago marca el cupón como usado | M4-RF5, RF6 | Idem | — | Pagar y confirmar | Estudio Pagado, cupón Usado, el asiento guarda el código | Automatizado `test_pago_mercadopago.py`; `test_seed.py` |
| CU-28 | Solo el paciente aplica cupones; solo el gerente genera | M4-RF6, M5-RF1 | — | Roles cruzados | Llamar a cada endpoint | 403 | Automatizado `test_pago_cupon.py`, `test_cupones_generar.py` |
| CU-29 | Los cupones quedan en la base | M5-RF1 a RF3 | Seed | — | Mirar los cupones CUP-0901 y CUP-0902 | CUP-0901 Vigente y de Joel; CUP-0902 Usado | Automatizado (base) `test_repositorio_cupones_supabase.py`, `test_seed.py`; manual |

## 7. Turnos de extracción (M6-RF1 a RF8)

| ID | Nombre | Req. | Precondiciones | Datos | Pasos | Resultado esperado | Estado |
|---|---|---|---|---|---|---|---|
| TU-01 | Hay 100 laboratorios de extracción | M6-RF1 | Sesión de paciente | — | Abrir «Sacar turno de extracción» | Mapa con 100 laboratorios distintos, repartidos por las provincias, cada uno con su próximo turno libre | Automatizado `test_turnos.py`, `test_turnos_supabase.py`; manual |
| TU-02 | Filtrar por provincia | M6-RF1 | — | Provincia «Córdoba» | Filtrar | Solo los de esa provincia | Automatizado `test_turnos.py` |
| TU-03 | Turnos de un día hábil | M6-RF2 | Día hábil futuro | Un martes | Pedir los turnos libres | 36 turnos de 15 minutos, desde las 9:00 hasta las 17:45 | Automatizado `test_turnos.py` |
| TU-04 | Bordes del horario de atención | M6-RF2 | Día hábil | 8:45; 9:00; 17:45; 18:00 | Reservar cada horario | 8:45 y 18:00: `turno_invalido`; 9:00 y 17:45: se reservan | Automatizado `test_turnos.py` (8:45, 9:00, 17:45, 18:00 en la regla) |
| TU-05 | Horario que no es múltiplo de 15 minutos | M6-RF2 | — | 9:10 | Reservar | 422 `turno_invalido` | Automatizado `test_turnos.py` |
| TU-06 | Fin de semana y feriado | M6-RF2 | — | Sábado 7/11/2026; lunes 23/11/2026 (feriado) | Pedir turnos libres y reservar | Sin turnos y con el motivo; reservar da `turno_invalido` | Automatizado `test_turnos.py` |
| TU-07 | Bordes de la fecha reservable | M6-RF2 | Hoy es lunes 2/11/2026 | Ayer; hoy; hoy + 60 días; hoy + 61 días | Pedir los turnos libres | Ayer y hoy + 61: 422 `fecha_fuera_de_rango`; hoy y hoy + 60: 200 | Automatizado `test_turnos.py` |
| TU-08 | Los turnos de hoy no incluyen los que ya pasaron | M6-RF2 | Hoy 10:07 | — | Pedir los turnos libres de hoy | El primero es el de las 10:15 y quedan 31 | Automatizado `test_turnos.py` |
| TU-09 | Reservar un turno libre | M6-RF4 | Estudio Pagado (2.º de Joel pagado) | Laboratorio 1, un horario libre | Reservar | Turno Programado; el estudio pasa a Turno sacado; se programa el recordatorio por mail 24 horas antes; aviso al paciente; se publican la orden de extracción y el consentimiento informado | Automatizado `test_turnos.py`, `test_turnos_supabase.py`; manual |
| TU-10 | Recordatorio con menos de 24 horas | M6-RF4 | — | Turno a menos de un día | Reservar | El recordatorio sale de inmediato (queda programado para ahora) | Automatizado `test_turnos.py` |
| TU-11 | Estudio en un estado que puede reservar (clase válida) | M6-RF3 | Estudio Pagado; estudio Autorizado | — | Reservar | Ambos pueden reservar | Automatizado `test_turnos.py` |
| TU-12 | Estudio en un estado que no puede reservar (clase inválida) | M6-RF3 | Estudio Creado; Rechazado | — | Reservar | 409 `estudio_no_habilitado`; no se guarda ningún turno | Automatizado `test_turnos.py`, `test_turnos_supabase.py` (Creado); manual (Rechazado) |
| TU-13 | **Turno ocupado** (dos pacientes, el mismo turno) | M6-RF5 | Dos estudios Pagados, de dos pacientes | Mismo laboratorio y horario | El paciente A reserva; el paciente B reserva el mismo turno | B recibe 409 `turno_ocupado` («ese turno se ocupó…») y se le muestran los turnos libres actualizados; su estudio sigue Pagado y puede elegir otro; el turno es de A | Automatizado `test_turnos.py`, `test_turnos_supabase.py`; manual con dos navegadores |
| TU-14 | **Reserva simultánea del mismo turno** (carrera) | M6-RF5 | Dos estudios Pagados | Mismo turno, a la vez | Dos pacientes envían la reserva al mismo tiempo | Uno la gana; el otro recibe 409 `turno_ocupado` y **no** un error 500; queda un solo turno Programado en ese horario y solo el ganador pasa a Turno sacado | Automatizado (base) `test_turnos_supabase.py` (el otro pedido gana entre la lectura y la escritura) |
| TU-15 | El mismo horario en otro laboratorio | M6-RF1 | — | Mismo horario, laboratorios 1 y 2 | Reservar en cada uno | Ambos se reservan: cada laboratorio tiene su turnero | Automatizado `test_turnos.py` |
| TU-16 | **El estudio ya tiene turno** | M6-RF4 | Estudio con turno Programado | Otro horario | Reservar un segundo turno | 409 `ya_tiene_turno` («El estudio ya tiene un turno de extracción») | Automatizado `test_turnos.py`, `test_turnos_supabase.py` |
| TU-17 | Reserva doble del mismo estudio a la vez | M6-RF4 | Estudio Pagado | Dos pedidos simultáneos | Enviar dos reservas | Queda un solo turno Programado; el segundo recibe `ya_tiene_turno` | Automatizado (base) `test_turnos_supabase.py` |
| TU-18 | Si el estudio no puede cambiar de estado, el turno se libera | M6-RF4 | Cambio de estado falla (otro pedido lo cambió) | — | Reservar | Error 409; el turno queda Cancelado y el horario libre; el estudio no cambia | Automatizado (base) `test_turnos_supabase.py` |
| TU-19 | Laboratorio o estudio inexistente o ajeno | M6-RF4 | — | Laboratorio 999; estudio de otro paciente | Reservar | 404 en ambos casos | Automatizado `test_turnos.py`, `test_turnos_supabase.py` |
| TU-20 | Orden de extracción y consentimiento | M6-RF6 | Turno Programado | — | Descargar los dos PDF | Orden con fecha, hora, laboratorio e indicaciones; consentimiento para imprimir (se entrega firmado en papel) | Automatizado `test_turnos_documentos.py`; manual |
| TU-21 | Los documentos dejan de estar vigentes con el turno | M6-RF6 | Turno Cancelado | — | Descargar | Error `turno_no_vigente` | Automatizado `test_turnos_documentos.py` |
| TU-22 | Cancelar un turno futuro | M6-RF7 | Turno de un estudio Pagado | — | Cancelar desde «Mis turnos» | Turno Cancelado; **el horario queda libre**; se anula el recordatorio; el estudio vuelve a Pagado; aviso al paciente | Automatizado `test_turnos_cancelacion.py`, `test_turnos_supabase.py`; manual |
| TU-23 | El estudio Autorizado vuelve a Autorizado | M6-RF7 | Turno de un estudio Autorizado | — | Cancelar | Estudio Autorizado | Automatizado `test_turnos_cancelacion.py` |
| TU-24 | Turno cancelado queda libre para otra persona | M6-RF7 | Turno cancelado | Otro paciente | Reservar el mismo horario | Se reserva sin error | Automatizado `test_turnos_cancelacion.py`, `test_turnos_supabase.py` |
| TU-25 | Borde de la hora al cancelar | M6-RF7 | Reloj fijado | Turno 1 minuto en el futuro; turno cuya hora ya pasó | Cancelar cada uno | El futuro se cancela; el pasado da `turno_pasado` y no se registra nada | Automatizado `test_turnos_cancelacion.py` (turno pasado); manual (borde exacto) |
| TU-26 | Cancelar dos veces y cancelar el turno de otro | M6-RF7 | — | Turno ya cancelado; turno de otro paciente | Cancelar | `turno_no_vigente`; 404 | Automatizado `test_turnos_cancelacion.py`, `test_turnos_supabase.py` |
| TU-27 | Cancelar el turno de un remuestreo | M6-RF7, RF10 | Estudio con remuestreo y turno nuevo | — | Cancelar | El estudio sigue en Turno sacado (no vuelve a Pagado) y se habilita otra reserva | Automatizado `test_turnos_remuestreo.py` |
| TU-28 | Registrar una inasistencia | M6-RF8 | Turno cuya hora ya pasó | — | Como administrativo, registrar la inasistencia | Turno Ausente; aviso con la cantidad acumulada; el estudio sigue en Turno sacado y puede reservar de nuevo | Automatizado `test_turnos_inasistencia.py`, `test_turnos_supabase.py` |
| TU-29 | Inasistencia de un turno futuro | M6-RF8 | Turno por venir | — | Registrar | Error `turno_futuro` | Automatizado `test_turnos_inasistencia.py` |
| TU-30 | Límite de 5 inasistencias (4, 5 y 6) | M6-RF8 | Estudio con inasistencias acumuladas | 4.ª, 5.ª y 6.ª | Registrar cada una | A la 5.ª avisa que llegó al límite; **no bloquea** nada (pendiente P2) | Automatizado `test_turnos_inasistencia.py` (hasta la 5.ª); manual (6.ª) |
| TU-31 | La agenda del laboratorio | M6-RF8 | Turnos Programados | — | Como administrativo, ver la agenda | Lista los turnos Programados, del más próximo al más lejano | Automatizado `test_turnos_inasistencia.py` |
| TU-32 | Permisos de los turnos | M6-RF1 a RF8 | — | Administrativo en los endpoints del paciente; paciente en los del administrativo | Llamar a cada uno | 403 | Automatizado `test_turnos.py`, `test_turnos_cancelacion.py`, `test_turnos_inasistencia.py` |
| TU-33 | El turno queda guardado en la base | M6-RF4 | Seed | — | Reservar, reiniciar el backend y abrir «Mis turnos» | El turno sigue; el horario sigue ocupado; el estudio sigue en Turno sacado y el historial dice quién lo cambió | Automatizado (base) `test_turnos_supabase.py`, `test_repositorio_turnos_supabase.py`; manual |
| TU-34 | El recordatorio vencido se envía al paciente | M6-RF4 | Turno reservado; llegó la hora del recordatorio (24 h antes, o de inmediato si faltaba menos) | — | Llamar a `POST /turnos/recordatorios/enviar` con el secreto del programador | Un aviso por mail al paciente con laboratorio, fecha y hora; el recordatorio queda marcado como enviado; la respuesta trae `reminder-<turno>` | Automatizado `test_turnos_recordatorios.py`, `test_repositorio_turnos_supabase.py` |
| TU-35 | Recordatorio que todavía no vence | M6-RF4 | Turno dentro de una semana | — | Enviar los recordatorios | No sale ningún aviso; sale cuando llega su hora | Automatizado `test_turnos_recordatorios.py` |
| TU-36 | Turno cancelado o que ya empezó | M6-RF4, RF7 | Turno cancelado; turno cuyo horario ya pasó | — | Enviar los recordatorios | No sale ningún aviso | Automatizado `test_turnos_recordatorios.py` |
| TU-37 | Un recordatorio no sale dos veces | M6-RF4 | Recordatorio ya enviado | — | Enviar los recordatorios de nuevo; dos corridas a la vez | Se envía una sola vez; la segunda corrida informa 0 enviados | Automatizado `test_turnos_recordatorios.py`, `test_repositorio_turnos_supabase.py` |
| TU-38 | El aviso falla y se reintenta | M6-RF4 | Módulo de avisos caído | — | Enviar; restablecer el módulo; enviar de nuevo | La primera corrida informa 1 fallido y deja el recordatorio sin enviar; la segunda lo envía y no se repite | Automatizado `test_turnos_recordatorios.py` |
| TU-39 | El endpoint exige el secreto | M6-RF4 | `RECORDATORIOS_SECRET` definido | Sin encabezado; encabezado equivocado; secreto sin configurar | `POST /turnos/recordatorios/enviar` | 401 `secreto_invalido` en los dos primeros; 503 `recordatorios_no_configurados` si el servidor no tiene secreto; no se envía nada | Automatizado `test_turnos_recordatorios.py` |
| TU-40 | El bucle interno viene apagado | M6-RF4 | Sin `RECORDATORIOS_LOOP` | — | Levantar el backend | No corre ningún envío; con `RECORDATORIOS_LOOP=true` corre cada `RECORDATORIOS_INTERVALO_SEGUNDOS` (mínimo 30) y sigue aunque una corrida falle | Automatizado `test_turnos_recordatorios.py` (apagado por defecto y comportamiento del bucle); manual (arranque con la app) |

## 8. Muestra de sangre (M6-RF9)

| ID | Nombre | Req. | Precondiciones | Datos | Pasos | Resultado esperado | Estado |
|---|---|---|---|---|---|---|---|
| MU-01 | Muestra de 1,99 ml (justo debajo del viejo umbral) | M6-RF9 | Estudio de Joel en Turno sacado | 1,99 ml | Como administrativo, notificar la muestra | El estudio pasa a **Listo para retirar**; el volumen se registra; el turno queda Realizado | Automatizado `test_turnos_muestra.py` |
| MU-02 | Muestra de 2 ml y de 2,5 ml | M6-RF9 | Idem | 2 ml; 2,5 ml | Notificar | Pasa a Listo para retirar | Automatizado `test_turnos_muestra.py` |
| MU-03 | Muestra de 0,5 ml sin remuestreo automático | M6-RF9, RF10 | Idem | 0,5 ml | Notificar | Pasa a Listo para retirar; **no se abre ningún remuestreo** | Automatizado `test_turnos_muestra.py`, `test_turnos_remuestreo.py` |
| MU-04 | Volumen máximo y volumen mínimo positivo | M6-RF9 | Idem | 50 ml; 0,01 ml | Notificar cada uno | Se aceptan | Manual |
| MU-05 | Volumen fuera de rango (clase inválida) | M6-RF9 | Idem | 0; −1; 51; «mucho» | Notificar | 422; no se registra ninguna muestra | Automatizado `test_turnos_muestra.py` |
| MU-06 | La misma notificación dos veces | M6-RF9 | Muestra ya notificada | — | Notificar de nuevo | 409 `sin_turno_vigente` («no se espera una muestra de sangre»); queda una sola muestra | Automatizado `test_turnos_muestra.py`, `test_turnos_supabase.py` |
| MU-07 | Estudio sin turno vigente o inexistente | M6-RF9 | Estudio Pagado sin turno; estudio 99999 | — | Notificar | 409 `sin_turno_vigente`; 404 | Automatizado `test_turnos_muestra.py`, `test_turnos_supabase.py` |
| MU-08 | La muestra se registra y el historial queda escrito | M6-RF9 | Estudio con turno | 1,5 ml | Notificar | Una fila en la tabla de muestras con el volumen; el historial del estudio dice de Turno sacado a Listo para retirar, con quién lo hizo | Automatizado (base) `test_turnos_supabase.py` |
| MU-09 | No necesita otra acción de personas | M6-RF9 | Idem | — | Notificar | Con solo la notificación el estudio queda listo; el turno sale de la agenda | Automatizado `test_turnos_muestra.py` |
| MU-10 | Permiso | M6-RF9 | — | Sesión de paciente, de transportista | Notificar | 403 (hasta definir cómo se autentica el actor externo, P7) | Automatizado `test_turnos_muestra.py` |

## 9. Remuestreo pedido por el administrativo (M6-RF10, N5)

| ID | Nombre | Req. | Precondiciones | Datos | Pasos | Resultado esperado | Estado |
|---|---|---|---|---|---|---|---|
| RE-01 | La lista solo trae estudios En viaje a Corea o En el área de bioinformática | M6-RF10 | Estudios en varios estados | — | Abrir «Pedir el remuestreo de un estudio» | Solo aparecen esos dos estados, con paciente y DNI, en orden; ningún otro (por ejemplo, uno En análisis) | Automatizado `test_turnos_remuestreo.py`, `test_remuestreables_supabase.py`; manual |
| RE-02 | Pedir desde En viaje a Corea (mala calidad) | M6-RF10 | 3.º estudio de Joel | Motivo «Mala calidad de la muestra», detalle «Llegó hemolizada» | Pedir el remuestreo | El estudio vuelve a Turno sacado, **sin costo y sin estudio nuevo**; queda en el historial; aviso al médico y al paciente | Automatizado `test_turnos_remuestreo.py`, `test_remuestreables_supabase.py`; manual |
| RE-03 | Pedir desde En el área de bioinformática | M6-RF10 | 2.º estudio de Carla | Idem | Pedir | Igual que RE-02 | Automatizado `test_turnos_remuestreo.py` |
| RE-04 | Estado que no permite el remuestreo (clases inválidas) | M6-RF10 | Estudios Creado, Pagado, Turno sacado, Listo para retirar, En análisis | — | Pedir el remuestreo de cada uno | 409 `estudio_sin_remuestreo_posible`; nada cambia | Automatizado `test_turnos_remuestreo.py`, `test_remuestreables_supabase.py` |
| RE-05 | Detalle obligatorio (borde de abajo) | M6-RF10 | Estudio En viaje a Corea | Detalle vacío; solo espacios; «ab» (2 caracteres); «abc» (3) | Pedir con cada uno | Vacío, espacios y «ab»: 422, no se pide; «abc»: se acepta | Automatizado `test_turnos_remuestreo.py` (vacío, espacios, «ab»); manual («abc») |
| RE-06 | Detalle demasiado largo (borde de arriba) | M6-RF10 | Idem | 300 caracteres; 301 caracteres | Pedir | 300: se acepta; 301: 422 | Manual |
| RE-07 | El detalle se guarda sin espacios sobrantes | M6-RF10 | Idem | «  Muestra coagulada.  » | Pedir | Se guarda «Muestra coagulada.» | Automatizado `test_turnos_remuestreo.py` |
| RE-08 | Motivo fuera de los dos válidos | M6-RF10 | Idem | Motivo «otro» | Pedir | 422 `motivo_invalido` | Automatizado `test_turnos_remuestreo.py` |
| RE-17 | El remuestreo pide confirmación | M6-RF10 | Estudio En viaje a Corea | Motivo y detalle completos | Pedir remuestreo | Se abre un diálogo que dice que se avisa al médico y al paciente y que no se puede deshacer; «Cancelar» no manda nada; confirmar manda el pedido una vez | Automatizado `RemuestreoPantalla.test.tsx` |
| RE-09 | Segundo pedido con uno pendiente | M6-RF10 | Estudio con remuestreo pendiente (1.º de Paula) | — | Pedir otro | 409 `remuestreo_pendiente`; el estudio sale de la lista de remuestreables | Automatizado `test_turnos_remuestreo.py`, `test_remuestreables_supabase.py` |
| RE-10 | Un remuestreo resuelto no impide pedir otro | M6-RF10 | El paciente ya reservó el turno nuevo y la muestra volvió a Corea | — | Pedir otro | Se acepta (el ciclo se puede repetir) | Automatizado `test_turnos_remuestreo.py` |
| RE-11 | El paciente queda habilitado para una nueva reserva sin costo | M6-RF3, RF10 | Remuestreo pedido | — | Como Joel, abrir «Sacar turno de extracción» | El estudio figura con la nueva reserva habilitada y el motivo; no se le cobra | Automatizado `test_turnos_remuestreo.py`, `test_remuestreables_supabase.py`; manual |
| RE-12 | La nueva reserva resuelve el remuestreo | M6-RF10 | RE-11 | Un turno libre | Reservar | El remuestreo deja de estar pendiente; la muestra anterior se conserva | Automatizado `test_turnos_remuestreo.py`, `test_turnos_supabase.py` |
| RE-13 | Estudio inexistente | M6-RF10 | — | Estudio 99999 | Pedir | 404 | Automatizado `test_turnos_remuestreo.py` |
| RE-14 | Solo el administrativo pide y lista | M6-RF10 | — | Paciente, médico | Pedir y listar | 403 | Automatizado `test_turnos_remuestreo.py`, `test_remuestreables_supabase.py` |
| RE-15 | ADN insuficiente informado por el bioinformático | M6-RF10 | Estudio En análisis por un bioinformático | Detalle opcional | Como bioinformático, informar | El estudio vuelve a Turno sacado y se habilita la nueva reserva; solo desde En análisis | Automatizado `test_turnos_remuestreo.py` |
| RE-16 | El remuestreo queda en la base con quién lo pidió | M6-RF10 | Seed (1.º estudio de Paula) | — | Mirar el estudio y su historial | Remuestreo pendiente con `requested_by` del administrativo; historial de En viaje a Corea a Turno sacado | Automatizado (base) `test_remuestreos_repositorio.py`, `test_remuestreables_supabase.py`, `test_seed.py`; manual |

## 10. Datos de ejemplo (T3)

| ID | Nombre | Req. | Precondiciones | Datos | Pasos | Resultado esperado | Estado |
|---|---|---|---|---|---|---|---|
| SE-01 | Hay un estudio en cada estado del ciclo | T3 | Base con el bloque N2 | — | `make seed` | Los 12 estados están representados; la tabla final lista estudio, paciente y estado | Automatizado (base) `test_seed.py`; manual contra Supabase |
| SE-02 | Todo cambio de estado pasa por `change_study_state` | T3 | Seed cargado | — | Revisar el historial de cada estudio | Cada estudio arranca en Creado y cada paso es una transición válida; el último coincide con el estado actual | Automatizado (base) `test_seed.py` |
| SE-03 | Es idempotente | T3 | Seed ya cargado | — | `make seed` otra vez | No se crea nada nuevo | Automatizado (base) `test_seed.py` |
| SE-04 | `--reset` borra solo las filas del seed | T3 | Seed cargado, más datos propios | — | `make seed ARGS=--reset` | Se borran los estudios, pacientes, cupones y cuentas del seed y se vuelven a cargar; el resto (incluida la cuenta de Joel) queda igual; ninguna tabla se vacía | Automatizado (base) `test_seed.py`; manual |
| SE-05 | Sin laboratorios, el seed avisa | T3 | Tabla de laboratorios vacía | — | `make seed` | Se detiene y dice que falta el bloque «MIGRACIÓN N2» | Automatizado (base) `test_seed.py` |

## 11. Cupones: cliente real (Exoma Care API v2) (M5-RF1 a RF5, M4-RF6, N6)

Con `INTEGRACION_CUPONES=real`, `CUPONES_URL` y `CUPONES_APIKEY` (ver `Recorrido_demo.md`, sección 5). **Se prueban a mano contra el módulo del otro grupo.** El módulo da **un cupón por paciente y por grupo en total, aunque ya lo haya usado**: en cada caso que entrega un cupón a un paciente hay que usar **un paciente nuevo**, y el paciente que ya recibió uno no se puede reutilizar. Si algo del módulo no se puede provocar a mano (el vencimiento a los 30 días, una demora que corte la conexión), solo se prueba con el test automático.

| ID | Nombre | Req. | Precondiciones | Datos | Pasos | Resultado esperado | Estado |
|---|---|---|---|---|---|---|---|
| CR-01 | Generar cupones: códigos de 8 caracteres hexadecimales | M5-RF1 | Modo real; gerente médico del grupo | Descuento 20, cantidad 2 | Generar cupones | Dos cupones Vigentes, con un código de 8 caracteres hexadecimales (por ejemplo `a3f9c01b`), distintos entre sí. El PDF dice `Código: <código>` y tiene el QR | Manual (módulo real). El mapeo tiene test automático con httpx simulado: `test_cupones_real.py` |
| CR-02 | El código de 8 caracteres se lee del PDF | M4-RF6 | Cupón asignado a un paciente nuevo | PDF del cupón | Como el paciente, adjuntar el PDF al aplicar el cupón | Se lee el código y se aplica; no hace falta que empiece con `CUP-` | Automatizado `test_cupones_real.py`; manual |
| CR-03 | Los estados del módulo se ven con el vocabulario de la plataforma | M5-RF1 a RF3 | Cupón recién generado | — | Generar; asignarlo al médico; asignarlo al paciente; pagar con él | `disponible`, `medico` y `paciente` se ven Vigente; después del pago, Usado. El módulo muestra `disponible`, `medico`, `paciente` y `usado` | Manual (módulo real). El mapeo tiene test automático con httpx simulado: `test_cupones_real.py` |
| CR-04 | Las columnas locales quedan al día | M5-RF2, RF3 | Idem | — | Después de cada paso mirar el médico y el paciente del cupón en la plataforma | El médico y el paciente del cupón coinciden con los del módulo; si el módulo rechaza un paso, la plataforma no lo registra | Manual (módulo real). El mapeo tiene test automático con httpx simulado: `test_cupones_real.py` |
| CR-05 | 400: cupón inválido o vencido | M4-RF6 | Un cupón vencido del grupo (a los 30 días), si el grupo puede dar uno | Código del cupón vencido | Asignarlo o canjearlo | 422 `cupon_invalido_o_vencido` («no es válido o está vencido») | Manual (módulo real). El mapeo tiene test automático con httpx simulado: `test_cupones_real.py` |
| CR-06 | 403: el grupo ya tiene otro gerente médico | M5-RF1, RF2 | El módulo ya registró a otro usuario como gerente del grupo | Segundo gerente médico | Generar o asignar cupones con el segundo gerente | 409 `gerente_distinto`, con el mensaje de que solo puede el otro gerente; no se guarda ningún cupón | Manual (módulo real). El mapeo tiene test automático con httpx simulado: `test_cupones_real.py` |
| CR-07 | 404: cupón que el módulo no conoce o que no es del actor | M5-RF2, RF3 | Cupón asignado al médico A | Código inexistente; código de otro grupo; el médico B entrega el cupón del médico A | Asignar cada uno | 404 `cupon_inexistente`; nada cambia en la plataforma | Manual (módulo real). El mapeo tiene test automático con httpx simulado: `test_cupones_real.py` |
| CR-08 | 409: un paciente recibe un solo cupón por grupo | M5-RF3 | Dos cupones del médico; un paciente nuevo | Los dos cupones al mismo paciente | Asignar el primero; asignar el segundo | El primero se asigna. El segundo da 409 `paciente_con_cupon_previo` («se permite uno por paciente, aunque ya lo haya usado»); el segundo cupón sigue con el médico | Manual (módulo real). El mapeo tiene test automático con httpx simulado: `test_cupones_real.py` |
| CR-09 | 409: el paciente ya tuvo un cupón aunque lo haya usado | M5-RF3 | El paciente de CR-08 pagó con su cupón (Usado) | Un tercer cupón al mismo paciente | Asignar | Da el mismo 409 `paciente_con_cupon_previo` | Manual (módulo real). El mapeo tiene test automático con httpx simulado: `test_cupones_real.py` |
| CR-10 | 409: cupón ya usado | M4-RF6 | Cupón Usado en el módulo | Estudio nuevo con presupuesto | Aplicar el código y pagar | No se registra el pago ni se cambia el estudio; el error es `cupon_ya_usado` (o el cupón se muestra Usado al aplicarlo) | Manual (módulo real). El mapeo tiene test automático con httpx simulado: `test_cupones_real.py` |
| CR-11 | Un cupón desconocido | M4-RF6 | — | Código `ffffffff` | Aplicar en «Pagar el estudio» | Se informa que el cupón no existe y se mantiene el importe | Automatizado `test_cupones_real.py`; manual |
| CR-12 | 401: la clave no es válida | M5-RF1 | `CUPONES_APIKEY` equivocada | — | Generar cupones | 503: el módulo no está disponible; no se guarda nada; **la clave no aparece en pantalla, en la respuesta ni en el log** | Manual (módulo real). El mapeo tiene test automático con httpx simulado: `test_cupones_real.py` |
| CR-13 | Módulo caído, sin red o sin configurar | M5-RF5 | `CUPONES_URL` equivocada, sin red, o sin `CUPONES_URL`/`CUPONES_APIKEY` | — | Generar, asignar, aplicar y pagar con cupón | 503 (M10-RF3) en cada operación; no se registra ningún cambio en la plataforma | Manual (módulo real). El mapeo tiene test automático con httpx simulado: `test_cupones_real.py` |
| CR-14 | Una escritura que vence por tiempo no se repite | M5-RF2, RF3, M4-RF6 | — | Respuesta que tarda más de 15 s | Asignar o canjear | No se envía dos veces: se consulta el cupón; si el efecto ya está, cuenta como hecho; si no, falla como no disponible | Automatizado `test_cupones_real.py` (no se puede provocar a mano) |
| CR-15 | Lo que entrega el módulo al generar | M5-RF5 | Módulo que rechaza o no responde | — | Generar | No se muestran cupones nuevos ni se guardan | Automatizado `test_cupones_real.py`; manual |
| CR-16 | El cliente real no se usa si el modo es simulador | N6 | `INTEGRACION_CUPONES` sin definir | — | Generar y asignar cupones | Funciona con el simulador (`CUP-0001`…); no se llama a ningún módulo externo | Automatizado `test_cupones_real.py`, `test_cupones_generar.py` |

## 12. Obras sociales: cliente real (Grupo 9) (M4-RF3, RF4, RF7, RF8, RF9, N7)

Con `INTEGRACION_OBRAS_SOCIALES=real`, `OBRAS_SOCIALES_URL` y `OBRAS_SOCIALES_APIKEY`, y con el bloque «MIGRACIÓN obras sociales (cliente real)» de `supabase/schema.sql` ejecutado. **Se prueban a mano contra el módulo del otro grupo.** Cada paciente y estudio de prueba deja una solicitud en el módulo: conviene usar estudios nuevos.

| ID | Nombre | Req. | Precondiciones | Datos | Pasos | Resultado esperado | Estado |
|---|---|---|---|---|---|---|---|
| OR-01 | Lista de obras sociales del módulo | M4-RF3 | Modo real; paciente con un estudio con presupuesto | — | Abrir «Elegir la cobertura por obra social» | Se listan todas las obras sociales del módulo (todas las páginas), con su porcentaje; cada una se identifica por su id | Manual (módulo real). El mapeo tiene test automático con httpx simulado: `test_obras_sociales_real.py` |
| OR-02 | Buscar una obra social | M4-RF3 | Idem | Texto del nombre, de la sigla o del código RNOS | Pedir `GET /presupuesto_pago/obras-sociales?buscar=<texto>` | Solo las que coinciden; con más de 100 caracteres, 422 | Manual (módulo real). El mapeo tiene test automático con httpx simulado: `test_obras_sociales_real.py` |
| OR-03 | Elegir la obra social por su id | M4-RF3 | Idem | Una obra social de la lista | Elegirla y dejar el estudio a la espera | El estudio sigue Creado; en el módulo aparece la solicitud `pendiente`, con el nombre del paciente, la fecha de hoy (AAAA-MM-DD) y la referencia `genlab-estudio-<n>`. La plataforma guarda el id de la obra social y de la solicitud | Manual (módulo real). El mapeo tiene test automático con httpx simulado: `test_obras_sociales_real.py` |
| OR-04 | Elegir por nombre (compatibilidad) | M4-RF3 | Idem | `{"obra_social": "OSDE"}` | `POST .../cobertura` | Funciona igual; si se manda el id y el nombre, vale el id; si se manda un id que el módulo no lista, no se usa el nombre | Automatizado `test_obras_sociales_real.py`; manual |
| OR-05 | Obra social inexistente | M4-RF4 | Idem | Un id que no existe | Elegirla | 409 `obra_social_no_listada` (o 404 `obra_social_inexistente` si el módulo la rechaza al dar de alta); no se guarda la cobertura | Manual (módulo real). El mapeo tiene test automático con httpx simulado: `test_obras_sociales_real.py` |
| OR-06 | Autorizar: el porcentaje es el del módulo | M4-RF7, RF9 | Solicitud pendiente | — | Como administrativo, autorizar | El estudio pasa a Autorizado y se asienta la operación; el módulo muestra `autorizada`; **el porcentaje guardado es el que respondió el módulo**, no el de la lista | Manual (módulo real). El mapeo tiene test automático con httpx simulado: `test_obras_sociales_real.py` |
| OR-07 | Rechazar con motivo de 3 caracteres (borde) | M4-RF7 | Solicitud pendiente | Motivo «abc» | Rechazar | El estudio pasa a Rechazado; el módulo muestra `rechazada` con ese motivo | Manual (módulo real). El mapeo tiene test automático con httpx simulado: `test_obras_sociales_real.py` |
| OR-08 | Rechazar con motivo de 2 caracteres (borde) | M4-RF7 | Solicitud pendiente | Motivo «ab» | Rechazar | 422 antes de llamar al módulo; el estudio y la solicitud no cambian | Automatizado `test_obras_sociales_real.py`; manual |
| OR-09 | Rechazar con motivo largo (borde) | M4-RF7 | Solicitud pendiente | 500 y 501 caracteres | Rechazar | 500: se acepta; 501: 422 | Manual |
| OR-10 | Resolver dos veces | M4-RF7 | Solicitud ya autorizada en el módulo | — | Autorizar o rechazar desde la plataforma | 409 `solicitud_ya_resuelta` con «Actualizá el estado»; el estudio no cambia | Manual (módulo real). El mapeo tiene test automático con httpx simulado: `test_obras_sociales_real.py` |
| OR-11 | Actualizar el estado: la obra social ya respondió afuera | M4-RF7 | Solicitud resuelta llamando a la dirección del módulo a mano | — | Como administrativo, botón «Actualizar estado» de «Registrar la autorización de la obra social» (`POST .../estudios/{id}/autorizacion/actualizar-estado`) | El estudio sigue al módulo (Autorizado con su porcentaje y su asiento, o Rechazado con el motivo del módulo); responde `actualizado: true` | Manual (módulo real). El mapeo tiene test automático con httpx simulado: `test_obras_sociales_real.py` |
| OR-12 | Actualizar el estado sin novedades | M4-RF7 | Solicitud pendiente | — | Actualizar el estado | `estado_solicitud: pendiente`, `actualizado: false`; no se escribe nada en el módulo | Manual (módulo real). El mapeo tiene test automático con httpx simulado: `test_obras_sociales_real.py` |
| OR-13 | Actualizar un estudio sin solicitud, o ajeno al rol | M4-RF7 | Estudio sin cobertura; sesión de paciente | — | Actualizar el estado | 409 `sin_solicitud`; 403 para el paciente; 404 para un estudio que no existe | Automatizado `test_obras_sociales_real.py`; manual |
| OR-14 | Presentar una demanda (PDF) | M4-RF8 | Estudio Rechazado (OR-07) | PDF de menos de 5 MB | Como paciente, adjuntar la demanda | El módulo muestra `demanda_en_curso` y `demandas_presentadas = 1`; la plataforma guarda la demanda y avisa al administrativo | Manual (módulo real). El mapeo tiene test automático con httpx simulado: `test_obras_sociales_real.py` |
| OR-15 | Demanda sin resolver: la segunda se rechaza | M4-RF8 | Demanda en curso | Otro PDF | Adjuntar | 409 `demanda_en_curso`; no se guarda nada | Manual (módulo real). El mapeo tiene test automático con httpx simulado: `test_obras_sociales_real.py` |
| OR-16 | Demanda sobre una solicitud que no está rechazada | M4-RF8 | Estudio con la solicitud pendiente o autorizada | PDF | Adjuntar | 409 (la plataforma, o el módulo con `demanda_no_admitida`) | Manual (módulo real). El mapeo tiene test automático con httpx simulado: `test_obras_sociales_real.py` |
| OR-17 | Tamaño de la demanda (bordes) | M4-RF8 | Estudio Rechazado | PDF de 5 MB; PDF de 5 MB + 1 byte; archivo vacío | Adjuntar cada uno | 5 MB: se acepta; más de 5 MB: 413 (`demanda_demasiado_grande` si lo dice el módulo); vacío: 422 | Automatizado `test_demanda.py` (vacío y mayor al tope); manual (5 MB justos) |
| OR-18 | La demanda no es un PDF | M4-RF8 | Estudio Rechazado | Un archivo de texto con el nombre `.pdf` | Adjuntar | 422 `archivo_no_pdf`, sin llamar al módulo | Automatizado `test_demanda.py`; manual |
| OR-19 | Autorizar la demanda con su propio porcentaje | M4-RF8, RF9 | Demanda en curso | `{"resultado": "Autorizado", "porcentaje": 100}` | `POST .../estudios/{id}/autorizacion` | El módulo muestra `autorizada` con 100; el estudio pasa a Autorizado con 100 (el porcentaje que mandó el administrativo reemplaza al de la obra social) | Manual (módulo real). El mapeo tiene test automático con httpx simulado: `test_obras_sociales_real.py` |
| OR-20 | Autorizar la demanda sin porcentaje | M4-RF8 | Demanda en curso | Sin `porcentaje` | Autorizar | El módulo usa el porcentaje de la obra social y la plataforma guarda el que respondió | Manual (módulo real). El mapeo tiene test automático con httpx simulado: `test_obras_sociales_real.py` |
| OR-21 | Porcentaje fuera de rango o con muchos decimales (bordes) | M4-RF8 | Demanda en curso | −1; 0; 100; 100,01; 72,5; 72,555 | Autorizar con cada uno | −1, 100,01 y 72,555: 422 sin llamar al módulo; 0, 100 y 72,5: se aceptan (72,5 se guarda **redondeado a 73**, porque la columna es entera) | Automatizado `test_obras_sociales_real.py` (−1, 100,01, 50,123); manual (los demás) |
| OR-22 | Rechazar la demanda y volver a presentar otra | M4-RF8 | Demanda en curso | Motivo de 3 o más caracteres; otro PDF | Rechazar la demanda; adjuntar otra | El estudio sigue Rechazado con el nuevo motivo; se puede adjuntar otra demanda y el módulo cuenta 2 | Manual (módulo real). El mapeo tiene test automático con httpx simulado: `test_obras_sociales_real.py` |
| OR-23 | Las direcciones y la clave no se muestran | M4-RF3, RF7 | Modo real, con el log en nivel INFO | — | Recorrer OR-03 a OR-22 mirando las respuestas y el log | Ninguna respuesta de la plataforma trae las direcciones de resolución ni sus tokens; en el log aparece `/simulacion/<token>/…` y nunca un token ni la clave | Automatizado `test_obras_sociales_real.py`; manual |
| OR-24 | La llamada se arma con nuestra dirección base | M4-RF7 | Módulo que devuelve direcciones con otro host | — | Autorizar | La llamada va a `OBRAS_SOCIALES_URL` + `/simulacion/<token>/autorizar`, nunca al host de la respuesta | Automatizado `test_obras_sociales_real.py` |
| OR-25 | 401, módulo caído, sin red o sin configurar | M10-RF3 | Clave o URL equivocada; sin red | — | Listar, elegir, autorizar, rechazar, adjuntar la demanda, actualizar el estado | 503 en cada una; la plataforma no guarda nada; la clave no aparece | Manual (módulo real). El mapeo tiene test automático con httpx simulado: `test_obras_sociales_real.py` |
| OR-26 | Una escritura que vence por tiempo no se repite | M4-RF7, RF8 | — | Respuesta que tarda más de 15 s | Dar de alta, resolver o adjuntar | No se envía dos veces: se consulta la solicitud; si el efecto ya está, cuenta como hecho; si no, falla como no disponible | Automatizado `test_obras_sociales_real.py` (no se puede provocar a mano) |
| OR-27 | Una cobertura anterior a la migración | M4-RF7 | Cobertura guardada antes de las columnas nuevas (sin direcciones) | — | Autorizarla | Se responde solo en la plataforma, sin llamar al módulo | Automatizado `test_obras_sociales_real.py` |
| OR-28 | El modo simulador es el predeterminado | N7 | `INTEGRACION_OBRAS_SOCIALES` sin definir | — | Elegir, autorizar, rechazar y adjuntar una demanda | Funciona con el simulador (Obra social de ejemplo 70 %, OSDE 80 %, Swiss Medical 60 %, Galeno 50 %), sin llamar a ningún módulo externo | Automatizado `test_obras_sociales_real.py`, `test_cobertura.py`, `test_autorizacion.py` |
| OR-29 | Los datos de ejemplo no gastan cupones reales | T3 | `INTEGRACION_CUPONES` en `real` | — | `make seed` | Se niega a correr, dice que el módulo de cupones es real y por qué (un cupón por paciente y grupo), y no cambia nada; tampoco corre con `--reset` | Automatizado (base) `test_seed.py` |
| OR-30 | Los datos de ejemplo con obras sociales reales no escriben en el módulo | T3 | `INTEGRACION_OBRAS_SOCIALES=real`, cupones en simulador | — | `make seed` | Una sola lectura del listado real (OSDE por su RNOS 4-0080-0, 85 %); las coberturas quedan guardadas sin solicitud; registrar la autorización, actualizar el estado y la demanda no llaman al módulo; si OSDE no figura, se detiene y no cambia nada | Automatizado (base) `test_seed.py` |
| OR-31 | El listado de obras sociales está acotado | M4-RF3 | Módulo con cientos de obras sociales | — | Abrir la lista de obras sociales | Se piden páginas de 50 y se muestran como máximo 100; el cliente real lee como máximo 4 páginas | Automatizado `test_integration_robustness.py` |
| OR-32 | Un módulo lento da 503 y no cuelga la pantalla | M4-RF3, M10-RF3 | Módulo que tarda más de 15 s en listar | — | Abrir la lista de obras sociales | A los 15 s responde 503 con el mensaje de módulo no disponible; el listado completo tiene un plazo total de 15 s | Automatizado `test_integration_robustness.py` |
| SN-01 | Una búsqueda de síntomas de menos de 3 caracteres no llama al módulo | — | `INTEGRACION_SNOMED=real` | Texto de 0, 1 y 2 caracteres (y solo espacios) | Buscar un síntoma | Lista vacía y ninguna llamada a SNOMED; con 3 caracteres sí se consulta | Automatizado `test_integration_robustness.py` |
| CD-01 | CDSS: el primer pedido tolera el arranque en frío | — | `INTEGRACION_CDSS=real` | Servicio dormido (unos 28 s) | Pedir el diagnóstico | Plazo de 45 s por llamada | Automatizado `test_integration_robustness.py` |
| CD-02 | CDSS: un reintento ante timeout o error de conexión | — | Idem | Timeout o error de conexión en la primera llamada | Pedir el diagnóstico | Se reintenta una vez, fijando de nuevo la estrategia (`PUT /configuracion/estrategia`) antes del `POST /diagnostico`; si falla de nuevo, se informa el error | Automatizado `test_integration_robustness.py` |
| CD-03 | CDSS: un 4xx o un 500 no se reintentan | — | `INTEGRACION_CDSS=real` | 400, 401, 404, 422 o 500 | Pedir el diagnóstico | Un solo intento; se informa el error | Automatizado `test_integration_robustness.py` |
| CD-04 | CDSS: un 502, 503 o 504 se reintenta una vez | — | Idem | 502, 503 o 504 (el servicio está despertando) | Pedir el diagnóstico | Se reintenta una vez, fijando de nuevo la estrategia antes del diagnóstico; si vuelve a fallar, se informa el error | Automatizado `test_integration_robustness.py` |
| PR-20 | Un paciente no accede al estudio de otro | M4-RF5, M6 | Dos pacientes; el estudio del otro con presupuesto, cupón y turno | Id del estudio (y del turno) del otro paciente | Cobertura, pago, condiciones, cobro, «Ya pagué», confirmar un pago del otro, cupón (código y PDF), quitar cupón, demanda, reservar, cancelar, orden de extracción y consentimiento | 404 en todos, igual que un estudio inexistente; el estudio del otro no cambia, no hay asientos ni cobros en Mercado Pago; las listas solo traen lo propio | Automatizado `test_propiedad_de_estudios.py` |
| PR-21 | Cupones de otro paciente | M4-RF6 | Cupón asignado a otro paciente | Su código; su PDF | Aplicarlo a un estudio propio; descargar su PDF | 409 `cupon_de_otro_paciente`; 404 en el PDF | Automatizado `test_propiedad_de_estudios.py` |

## 13. Matriz de trazabilidad (requerimiento × caso)

| Requerimiento | Casos |
|---|---|
| M4-RF1 Bandeja y presupuesto fijo | PR-01 a PR-12 |
| M4-RF2 Aviso al emitir | PR-07 |
| M4-RF3 Elegir cobertura | CO-01, CO-02, CO-04 a CO-07, CO-13, CO-15, OR-01 a OR-04 |
| M4-RF4 Obra social no listada | CO-03, OR-05 |
| M4-RF5 Pago particular simulado | PA-01 a PA-14 |
| M4-RF5 (nuevo) Pago con Mercado Pago | MP-01 a MP-29, CU-25 a CU-27 |
| M4-RF6 Cupón de descuento | CU-12 a CU-28, CR-02, CR-05, CR-10, CR-11, CR-14 |
| M4-RF7 Respuesta de la obra social | CO-08 a CO-13, CO-20 a CO-24, OR-06 a OR-13, OR-23 a OR-27 |
| M4-RF8 Demanda y reautorización | CO-16 a CO-21, OR-14 a OR-22 |
| M4-RF9 Autorizado es autorizado y pagado | CO-08, CO-14, OR-06, OR-19 |
| M5-RF1 Generar cupones | CU-01 a CU-05, CU-28, CR-01, CR-03, CR-06, CR-12 |
| M5-RF2 Asignar al médico | CU-06 a CU-08, CR-04, CR-06, CR-07 |
| M5-RF3 Asignar al paciente | CU-09, CU-11, CR-07 a CR-09 |
| M5-RF4 Sin cupones, se deshabilita | CU-10 |
| M5-RF5 El módulo rechaza | CU-05, CR-13, CR-15 |
| M6-RF1 Mapa de laboratorios | TU-01, TU-02, TU-15, TU-32 |
| M6-RF2 Regla de los turnos | TU-03 a TU-08 |
| M6-RF3 Quién puede sacar turno | TU-11, TU-12, RE-11 |
| M6-RF4 Reservar | TU-09, TU-10, TU-12, TU-16 a TU-19, TU-33 a TU-40 |
| M6-RF5 Turno ocupado | TU-13, TU-14 |
| M6-RF6 Orden y consentimiento | TU-20, TU-21 |
| M6-RF7 Cancelar | TU-22 a TU-27 |
| M6-RF8 Inasistencias | TU-28 a TU-31 |
| M6-RF9 Notificación de la muestra | MU-01 a MU-10 |
| M6-RF10 Remuestreo | RE-01 a RE-17, MU-03, TU-27 |
| T3 Datos de ejemplo | SE-01 a SE-05, OR-29 |
| N6 Cliente real de Cupones (Exoma Care v2) | CR-01 a CR-16 |
| N7 Cliente real de Obras sociales (Grupo 9) | OR-01 a OR-29 |
| M10-RF3 Módulo caído | CR-12 a CR-14, OR-25, OR-26 |

## 14. Resumen de cobertura automática

| Área | Casos | Automatizados (o con parte automatizada) | Solo manuales |
|---|---|---|---|
| Presupuesto (PR) | 12 | 12 | 0 |
| Cobertura (CO) | 24 | 24 | 0 |
| Pago simulado (PA) | 11 | 10 | 1 (PA-02) |
| Mercado Pago (MP) | 29 | 25 | 4 (MP-25 a MP-28) |
| Cupones (CU) | 29 | 29 | 0 |
| Turnos (TU) | 40 | 40 | 0 (TU-40 tiene una parte manual) |
| Muestra (MU) | 10 | 9 | 1 (MU-04) |
| Remuestreo (RE) | 17 | 16 | 1 (RE-06) |
| Datos de ejemplo (SE) | 5 | 5 | 0 |
| Cupones, cliente real (CR) | 16 | 5 (algunos con una parte manual) | 11 (el mapeo de errores tiene test con httpx simulado) |
| Obras sociales, cliente real (OR) | 29 | 12 (algunos con una parte manual) | 17 (el mapeo de errores tiene test con httpx simulado) |

Algunos casos tienen una parte automatizada y una parte manual (por ejemplo, un borde que el test no prueba): están marcados en la columna «Estado». Los casos «Manual» están pendientes de ejecutar y hay que registrar su resultado antes del coloquio.

## 15. No implementado (sin casos de prueba)

Estas funciones figuran en los requerimientos o en los issues T3 y T5, pero **no existen** en el sistema, así que no se escriben casos para ellas. Cuando se implementen, se agregan.

| Funcionalidad | Dónde se pide | Por qué no hay casos |
|---|---|---|
| Plan de cuotas con importe y fecha de vencimiento por cuota, y estado **pendiente, pagada o vencida** | Informe 3.3, M4-RF10 a RF12; issue #88 | El grupo acordó en el issue #88 que las cuotas las maneja Mercado Pago: la plataforma guarda un único pago con la cantidad de cuotas elegida, el valor de la cuota y el id del pago. No hay estado por cuota ni vencimientos. |
| Cuándo pasa el estudio a Pagado (primera cuota o todas) | M4-RF12 [a confirmar] | Depende de lo anterior: hoy el estudio pasa a Pagado cuando se aprueba el pago único. |
| Qué pasa si una cuota vence y el estudio ya tiene turno | Issue #19 | Sin vencimientos de cuota no aplica. |
| Factura con ARCA en homologación | M4-RF13 [deseo], N8 | No se implementó. |
| **Historia clínica con permisos** (médicos autorizados) | Issue #5 y #3 (cambios del informe) | No hay módulo, tablas ni endpoints. |
| **Auditoría de cambios** | Issue #5 y #3 (cambios del informe) | No hay registro de cambios más allá del historial de estados del estudio. |
| Prueba del recordatorio con el **módulo real de Avisos** | M6-RF4 | El cliente real de Avisos no existe (`AvisosReal` lanza `NotImplementedError`). El recordatorio se envía por la interfaz del adaptador y, con el simulador, el aviso no llega a nadie. La clave `reminder-<turno>` todavía no viaja al módulo: la interfaz no tiene ese parámetro. |
| Sacar el estudio de su **lote** al pedir el remuestreo | M6-RF10 | Pendiente de coordinar con el módulo de lotes (el lote todavía no se guarda en la base). |
| Notificación de la muestra por **bot de Telegram** | M6-RF9 [deseo], P7 | Se usa un endpoint con sesión de administrativo y un simulador. |
| Bloqueo o pérdida del pago al llegar a 5 inasistencias | M6-RF8, P2 | Por decisión pendiente, solo avisa y no bloquea (eso sí tiene caso: TU-30). |
| Cliente real de **Avisos** (MA7): `Idempotency-Key`, 202 en cola y consulta del aviso | N/A | Sigue siendo un simulador: con `INTEGRACION_AVISOS=real` ninguna alta ni aviso funciona. |
