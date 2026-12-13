"""Facturas en la tabla `invoices` de Supabase (una por pago: `payment_id` es único)."""

from collections.abc import Iterable
from datetime import date
from decimal import Decimal

from app.core.supabase_tables import select_in, table
from app.modules.facturacion.repositorio import Factura, RepositorioFacturas

COLUMNAS = (
    "id, study_id, payment_id, status, invoice_type, point_of_sale, number, cae, cae_due_date, "
    "amount, currency, issuer_cuit, error, simulated, created_at"
)


def _factura(fila: dict) -> Factura:
    return Factura(
        id=fila["id"],
        estudio_id=fila["study_id"],
        payment_id=fila["payment_id"],
        estado=fila["status"],
        tipo=fila["invoice_type"],
        punto_de_venta=fila["point_of_sale"],
        numero=fila["number"],
        cae=fila["cae"],
        vencimiento_cae=date.fromisoformat(fila["cae_due_date"]) if fila["cae_due_date"] else None,
        importe=Decimal(str(fila["amount"])),
        moneda=fila["currency"],
        cuit_emisor=fila["issuer_cuit"],
        error=fila["error"],
        simulada=fila["simulated"],
        creada=fila["created_at"],
    )


class RepositorioFacturasSupabase(RepositorioFacturas):
    def buscar_por_pago(self, payment_id: int) -> Factura | None:
        filas = (
            table("invoices").select(COLUMNAS).eq("payment_id", payment_id).limit(1).execute().data
        )
        return _factura(filas[0]) if filas else None

    def buscar_por_estudio(self, estudio_id: int) -> Factura | None:
        filas = (
            table("invoices")
            .select(COLUMNAS)
            .eq("study_id", estudio_id)
            .order("id", desc=True)
            .limit(1)
            .execute()
            .data
        )
        return _factura(filas[0]) if filas else None

    def listar_de_estudios(self, estudio_ids: Iterable[int]) -> list[Factura]:
        return [_factura(f) for f in select_in("invoices", COLUMNAS, "study_id", list(estudio_ids))]

    def guardar(self, factura: Factura) -> Factura:
        datos = {
            "study_id": factura.estudio_id,
            "payment_id": factura.payment_id,
            "status": factura.estado,
            "invoice_type": factura.tipo,
            "point_of_sale": factura.punto_de_venta,
            "number": factura.numero,
            "cae": factura.cae,
            "cae_due_date": factura.vencimiento_cae.isoformat()
            if factura.vencimiento_cae
            else None,
            "amount": str(factura.importe),
            "currency": factura.moneda,
            "issuer_cuit": factura.cuit_emisor,
            "error": factura.error,
            "simulated": factura.simulada,
        }
        # `payment_id` es único: dos confirmaciones a la vez dejan una sola factura.
        fila = table("invoices").upsert(datos, on_conflict="payment_id").execute().data[0]
        return _factura(fila)
