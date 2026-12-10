"""El PDF del comprobante de factura electrónica (simulado).

Usa el encabezado y el pie de GenLab (`app.documentos.brand`). La leyenda de que no tiene validez
fiscal va arriba, bien visible, y se dice con texto, no solo con color.
"""

from app.documentos.brand import Card, Document, Field, format_date
from app.modules.facturacion.repositorio import Factura

LEYENDA = "COMPROBANTE SIMULADO, SIN VALIDEZ FISCAL"


def _importe(factura: Factura) -> str:
    entero, decimales = f"{factura.importe:,.2f}".split(".")
    return f"{factura.moneda} {entero.replace(',', '.')},{decimales}"


def documento_pdf(factura: Factura, paciente: str) -> bytes:
    documento = Document(
        "Comprobante",
        title=f"Comprobante {factura.numero_completo}",
        reference=f"{factura.tipo} {factura.numero_completo}",
    )
    documento.title_block(
        f"{factura.tipo} {factura.numero_completo}",
        f"Estudio {factura.estudio_id} · Emitido el {format_date(factura.creada)}"
        if factura.creada
        else f"Estudio {factura.estudio_id}",
    )
    documento.notice(
        "Este comprobante es un ejemplo generado por el simulador de ARCA: no sirve como factura.",
        label=LEYENDA,
        tone="warn",
    )
    documento.cards(
        Card(
            "Emisor",
            (
                Field("Razón social", "GenLab (ejemplo)", full=True),
                Field("CUIT (ficticio)", factura.cuit_emisor or "-"),
                Field("Punto de venta", f"{factura.punto_de_venta:04d}"),
            ),
        ),
        Card(
            "Cliente",
            (
                Field("Paciente", paciente, full=True),
                Field("Condición", "Consumidor final", full=True),
            ),
        ),
    )
    documento.cards(
        Card(
            "Comprobante",
            (
                Field("Tipo", factura.tipo),
                Field("Número", factura.numero_completo or "-"),
                Field("CAE", factura.cae or "-", full=True),
                Field(
                    "Vencimiento del CAE",
                    factura.vencimiento_cae.strftime("%d/%m/%Y")
                    if factura.vencimiento_cae
                    else "-",
                ),
            ),
        ),
        Card(
            "Importe total",
            (Field("Total", _importe(factura), size=16, full=True),),
            highlight=True,
        ),
    )
    return documento.build()
