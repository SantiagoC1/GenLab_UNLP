"""Adaptador de ARCA (ex AFIP): emisión de comprobantes de factura electrónica.

Todo queda simulado (issue #93): `ArcaSimulador` es el único modo disponible y `ArcaReal` falla
con un mensaje claro. Qué cambiaría para pasar a real está en docs/ARCA_SIMULADO.md.
"""

import hashlib
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal

from app.core.config import get_settings

# Factura C a consumidor final, sin desglose de IVA (simplificación declarada en la documentación).
TIPO_COMPROBANTE = "Factura C"
CODIGO_TIPO_COMPROBANTE = 11
PUNTO_DE_VENTA = 1
# CUIT ficticio, claramente de ejemplo: nunca el de una persona o empresa real.
CUIT_EMISOR_EJEMPLO = "00-00000000-0"
RAZON_SOCIAL_EJEMPLO = "GenLab (ejemplo)"
# Días de vigencia del CAE que da el simulador.
VIGENCIA_CAE_DIAS = 10


class ArcaError(Exception):
    """ARCA no pudo emitir el comprobante."""


@dataclass(frozen=True)
class Comprobante:
    tipo: str
    punto_de_venta: int
    numero: int
    cae: str
    vencimiento_cae: date
    importe: Decimal
    moneda: str
    cuit_emisor: str
    simulado: bool

    @property
    def numero_completo(self) -> str:
        return f"{self.punto_de_venta:04d}-{self.numero:08d}"


class ArcaIntegracion(ABC):
    @abstractmethod
    def emitir_comprobante(
        self, numero: int, importe: Decimal, moneda: str, fecha: datetime
    ) -> Comprobante:
        """Pide a ARCA el CAE de un comprobante. `numero` es el correlativo que corresponde."""


class ArcaSimulador(ArcaIntegracion):
    """Sin red y sin estado: el mismo pedido da siempre el mismo comprobante."""

    def emitir_comprobante(
        self, numero: int, importe: Decimal, moneda: str, fecha: datetime
    ) -> Comprobante:
        if numero < 1:
            raise ArcaError("El número del comprobante debe ser positivo.")
        semilla = f"{CUIT_EMISOR_EJEMPLO}|{CODIGO_TIPO_COMPROBANTE}|{PUNTO_DE_VENTA}|{numero}"
        cae = str(int(hashlib.sha256(semilla.encode()).hexdigest(), 16) % 10**14).zfill(14)
        return Comprobante(
            tipo=TIPO_COMPROBANTE,
            punto_de_venta=PUNTO_DE_VENTA,
            numero=numero,
            cae=cae,
            vencimiento_cae=fecha.date() + timedelta(days=VIGENCIA_CAE_DIAS),
            importe=importe,
            moneda=moneda,
            cuit_emisor=CUIT_EMISOR_EJEMPLO,
            simulado=True,
        )


class ArcaReal(ArcaIntegracion):
    def emitir_comprobante(
        self, numero: int, importe: Decimal, moneda: str, fecha: datetime
    ) -> Comprobante:
        raise ArcaError(
            "La integración real con ARCA no está implementada: usá INTEGRACION_ARCA=simulador."
        )


def obtener_arca() -> ArcaIntegracion:
    if get_settings().integracion_arca == "real":
        return ArcaReal()
    return ArcaSimulador()
