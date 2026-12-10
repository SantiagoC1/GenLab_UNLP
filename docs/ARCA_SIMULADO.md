# ARCA: factura electrónica simulada

Issue #93. Decisión del grupo: ARCA (ex AFIP) va **toda simulada**. Este documento dice qué
hace hoy la plataforma y qué habría que cambiar para pasar a una integración real.

## Qué hay hoy

- **Adaptador** en `backend/app/integrations/arca.py`, con la misma forma que las demás
  integraciones: una interfaz (`ArcaIntegracion`), el simulador y la clase real. La variable es
  `INTEGRACION_ARCA` (`simulador` por defecto, documentada en `.env.example`).
  - `simulador`: único modo disponible. No usa red ni estado: el mismo pedido da siempre el mismo
    comprobante.
  - `real`: clase `ArcaReal`, que falla con "La integración real con ARCA no está implementada".
    La factura queda **Pendiente** y se avisa a los administrativos; el pago no se toca.
- **Comprobante de ejemplo**: Factura C, punto de venta 1, número correlativo (es el id del pago,
  que ya es correlativo y único), CAE de 14 dígitos y vencimiento a 10 días, ambos
  determinísticos. El importe va en pesos con la misma cotización que Mercado Pago
  (`MERCADOPAGO_USD_RATE`). El CUIT es ficticio (`00-00000000-0`).
- **Tabla `invoices`** (`supabase/schema.sql`): un pago, una factura (`payment_id` único), con
  `simulated` en `true`, RLS activada y sin políticas (solo entra el backend).
- **Cuándo se emite**: al confirmarse un pago, tanto el pago simulado como Mercado Pago. Es
  idempotente. Un pago en cero (cupón del 100 %) no genera factura. Si ARCA o la base fallan, el
  pago **no se revierte**: la factura queda Pendiente, se avisa al rol administrativo del
  laboratorio (clave `invoice-pending-<pago>`) y se audita (`factura_pendiente`). Una nueva
  confirmación del mismo pago vuelve a intentar emitirla.
- **PDF**: `GET /facturacion/estudios/{id}/comprobante`, solo para el paciente dueño y el
  administrador general (el estudio de otro paciente responde 404). Lleva la leyenda
  "COMPROBANTE SIMULADO, SIN VALIDEZ FISCAL". `GET /facturacion/mis-comprobantes` lista los del
  paciente y es lo que usa el botón "Descargar comprobante".

## Simplificaciones declaradas

- **Factura C a consumidor final, sin desglose de IVA.** Es una simplificación: el tipo real
  (B o C) y el tratamiento del IVA dependen de la condición fiscal del laboratorio, que el grupo
  no define.
- No hay notas de crédito: un reembolso no anula la factura.
- No se guarda el CUIT ni el domicilio del paciente (el comprobante es a consumidor final).
- No hay una pantalla para reintentar facturas Pendientes: se reintentan al volver a confirmar
  el pago.

## Qué cambiaría para pasar a real

1. **CUIT y condición fiscal del laboratorio**: definir quién factura y con qué tipo de
   comprobante (A, B o C), y cómo se discrimina el IVA. Reemplaza al CUIT ficticio.
2. **Certificado de homologación**: generar el par de claves y el CSR, pedir el certificado de
   testing en ARCA y asociar el servicio `wsfe` al CUIT. Después, el de producción. El certificado
   y la clave son secretos del servidor (variables de entorno, nunca en el repositorio).
3. **WSFE (factura electrónica)**: implementar `ArcaReal.emitir_comprobante` con el flujo
   `WSAA` (ticket de acceso, firmado con el certificado) más `WSFEv1`: `FECompUltimoAutorizado`
   para el próximo número, `FECAESolicitar` para pedir el CAE y manejar rechazos y observaciones.
   El número deja de ser el id del pago: lo asigna ARCA por punto de venta.
4. **Tabla**: guardar el CAE y su vencimiento reales, y poner `simulated` en `false`. Hacer
   transiciones de `Pendiente` a `Emitida` con reintentos (hoy solo se reintenta al reconfirmar).
5. **PDF**: sacar la leyenda de comprobante simulado, agregar el código QR de ARCA y los datos
   fiscales completos del emisor.
6. **Pruebas**: probar contra homologación antes de activar `INTEGRACION_ARCA=real`.
