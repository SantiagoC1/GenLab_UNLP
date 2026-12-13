"""Las facturas de los pagos: una por pago.

`RepositorioFacturasSupabase` es la implementación real; la de memoria sirve para el desarrollo
sin base y como doble de pruebas.
"""

from abc import ABC, abstractmethod
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime
from decimal import Decimal

EMITIDA = "Emitida"
PENDIENTE = "Pendiente"


@dataclass(frozen=True)
class Factura:
    estudio_id: int
    payment_id: int
    estado: str
    importe: Decimal
    moneda: str
    tipo: str = "Factura C"
    punto_de_venta: int = 1
    numero: int | None = None
    cae: str | None = None
    vencimiento_cae: date | None = None
    cuit_emisor: str | None = None
    error: str | None = None
    simulada: bool = True
    id: int = 0
    creada: datetime | None = None

    @property
    def numero_completo(self) -> str | None:
        if self.numero is None:
            return None
        return f"{self.punto_de_venta:04d}-{self.numero:08d}"


class RepositorioFacturas(ABC):
    @abstractmethod
    def buscar_por_pago(self, payment_id: int) -> Factura | None:
        """La factura de ese pago, si ya se intentó emitir."""

    @abstractmethod
    def buscar_por_estudio(self, estudio_id: int) -> Factura | None:
        """La factura más reciente del estudio."""

    @abstractmethod
    def listar_de_estudios(self, estudio_ids: Iterable[int]) -> list[Factura]:
        """Las facturas de esos estudios."""

    @abstractmethod
    def guardar(self, factura: Factura) -> Factura:
        """Guarda la factura de un pago. Si ya hay una de ese pago la actualiza: un pago, una
        factura."""


class RepositorioFacturasEnMemoria(RepositorioFacturas):
    def __init__(self) -> None:
        self._por_pago: dict[int, Factura] = {}

    def buscar_por_pago(self, payment_id: int) -> Factura | None:
        return self._por_pago.get(payment_id)

    def buscar_por_estudio(self, estudio_id: int) -> Factura | None:
        propias = [f for f in self._por_pago.values() if f.estudio_id == estudio_id]
        return max(propias, key=lambda f: f.id, default=None)

    def listar_de_estudios(self, estudio_ids: Iterable[int]) -> list[Factura]:
        ids = set(estudio_ids)
        return [f for f in self._por_pago.values() if f.estudio_id in ids]

    def guardar(self, factura: Factura) -> Factura:
        anterior = self._por_pago.get(factura.payment_id)
        guardada = replace(
            factura,
            id=anterior.id if anterior else len(self._por_pago) + 1,
            creada=anterior.creada if anterior else datetime.now(UTC),
        )
        self._por_pago[factura.payment_id] = guardada
        return guardada


# Un solo almacén por proceso para el modo sin base (DEV_AUTH): las facturas sobreviven entre pedidos.
_EN_MEMORIA = RepositorioFacturasEnMemoria()


def repositorio_en_memoria_compartido() -> RepositorioFacturasEnMemoria:
    return _EN_MEMORIA


def obtener_repositorio_facturas() -> RepositorioFacturas:
    from app.modules.facturacion.repositorio_supabase import RepositorioFacturasSupabase

    return RepositorioFacturasSupabase()


def facturas_de_desarrollo(repositorio: RepositorioFacturas) -> RepositorioFacturas:
    """Con los estudios en memoria las facturas también van a memoria, salvo que ya sea un
    doble de prueba inyectado."""
    from app.modules.facturacion.repositorio_supabase import RepositorioFacturasSupabase

    if isinstance(repositorio, RepositorioFacturasSupabase):
        return _EN_MEMORIA
    return repositorio
