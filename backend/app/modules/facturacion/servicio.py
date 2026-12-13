"""Emitir la factura de un pago.

Se llama después de asentar el pago. Un fallo de ARCA (o de la base) nunca deshace el pago: la
factura queda Pendiente, se avisa a los administrativos y se audita.
"""

import logging
from datetime import datetime
from decimal import Decimal

from app.core.config import get_settings
from app.integrations.arca import ArcaIntegracion
from app.integrations.avisos import AvisosIntegracion
from app.modules.auditoria.service import record_audit_safely
from app.modules.facturacion.repositorio import (
    EMITIDA,
    PENDIENTE,
    Factura,
    RepositorioFacturas,
)
from app.modules.presupuesto_pago.importes import convertir_a_ars
from app.modules.presupuesto_pago.paciente import DESTINO_ADMINISTRATIVO, notify_role_safely

logger = logging.getLogger(__name__)


class FacturacionServicio:
    def __init__(
        self, repositorio: RepositorioFacturas, arca: ArcaIntegracion, avisos: AvisosIntegracion
    ) -> None:
        self.repositorio = repositorio
        self.arca = arca
        self.avisos = avisos

    def facturar_pago(
        self,
        estudio_id: int,
        payment_id: int,
        importe_usd: int,
        fecha: datetime,
        usuario_id: str | None = None,
    ) -> Factura | None:
        """Emite la factura del pago y la devuelve; es idempotente y nunca lanza.

        Con un importe en cero (cupón del 100 %) no hay nada que facturar. Si el pago ya tenía
        una factura Emitida la devuelve; si estaba Pendiente vuelve a intentarlo.
        """
        try:
            return self._facturar(estudio_id, payment_id, importe_usd, fecha, usuario_id)
        except Exception:
            logger.exception(
                "No se pudo facturar el pago %s del estudio %s", payment_id, estudio_id
            )
            return None

    def _facturar(self, estudio_id, payment_id, importe_usd, fecha, usuario_id) -> Factura | None:
        if importe_usd <= 0:
            return None
        existente = self.repositorio.buscar_por_pago(payment_id)
        if existente is not None and existente.estado == EMITIDA:
            return existente

        importe: Decimal = convertir_a_ars(importe_usd)
        moneda = get_settings().mercadopago_currency_id
        try:
            comprobante = self.arca.emitir_comprobante(payment_id, importe, moneda, fecha)
        except Exception as error:
            return self._dejar_pendiente(estudio_id, payment_id, importe, moneda, error, usuario_id)

        factura = self.repositorio.guardar(
            Factura(
                estudio_id=estudio_id,
                payment_id=payment_id,
                estado=EMITIDA,
                tipo=comprobante.tipo,
                punto_de_venta=comprobante.punto_de_venta,
                numero=comprobante.numero,
                cae=comprobante.cae,
                vencimiento_cae=comprobante.vencimiento_cae,
                importe=comprobante.importe,
                moneda=comprobante.moneda,
                cuit_emisor=comprobante.cuit_emisor,
                simulada=comprobante.simulado,
            )
        )
        # Solo datos del comprobante: nada del medio de pago.
        record_audit_safely(
            "estudio",
            str(estudio_id),
            "alta",
            usuario_id,
            {
                "cambio": "factura_emitida",
                "payment_id": str(payment_id),
                "numero": factura.numero_completo,
                "simulada": factura.simulada,
            },
        )
        return factura

    def _dejar_pendiente(
        self, estudio_id, payment_id, importe, moneda, error: Exception, usuario_id
    ) -> Factura:
        logger.warning(
            "ARCA no emitió la factura del pago %s (%s)", payment_id, type(error).__name__
        )
        motivo = str(error)[:300] or type(error).__name__
        factura = self.repositorio.guardar(
            Factura(
                estudio_id=estudio_id,
                payment_id=payment_id,
                estado=PENDIENTE,
                importe=importe,
                moneda=moneda,
                error=motivo,
            )
        )
        record_audit_safely(
            "estudio",
            str(estudio_id),
            "alta",
            usuario_id,
            {"cambio": "factura_pendiente", "payment_id": str(payment_id), "motivo": motivo},
        )
        notify_role_safely(
            integration=self.avisos,
            role=DESTINO_ADMINISTRATIVO,
            message=(
                f"No se pudo emitir la factura del pago del estudio {estudio_id}: "
                "quedó pendiente. El pago está registrado y no se revirtió."
            ),
            study_id=estudio_id,
            event_key=f"invoice-pending-{payment_id}",
        )
        return factura
