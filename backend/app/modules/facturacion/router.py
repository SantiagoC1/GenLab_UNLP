from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from pydantic import BaseModel

from app.core.enums import Rol
from app.core.errors import BusinessRuleError
from app.core.security import require_role
from app.modules.facturacion.documento import documento_pdf
from app.modules.facturacion.repositorio import (
    PENDIENTE,
    RepositorioFacturas,
    facturas_de_desarrollo,
    obtener_repositorio_facturas,
)
from app.modules.presupuesto_pago.repositorio import RepositorioEstudios, obtener_repositorio
from app.modules.presupuesto_pago.repositorio_supabase import RepositorioEstudiosSupabase

router = APIRouter(prefix="/facturacion", tags=["facturacion"])

exigir_paciente = require_role(Rol.PACIENTE)
exigir_descarga = require_role(Rol.PACIENTE, Rol.ADMINISTRADOR_GENERAL)


class ComprobanteResumen(BaseModel):
    estudio_id: int
    estado: str
    numero: str | None = None


def _facturas(estudios: RepositorioEstudios, facturas: RepositorioFacturas) -> RepositorioFacturas:
    return (
        facturas
        if isinstance(estudios, RepositorioEstudiosSupabase)
        else facturas_de_desarrollo(facturas)
    )


@router.get("/mis-comprobantes")
def mis_comprobantes(
    usuario: Annotated[dict, Depends(exigir_paciente)],
    estudios: Annotated[RepositorioEstudios, Depends(obtener_repositorio)],
    facturas: Annotated[RepositorioFacturas, Depends(obtener_repositorio_facturas)],
) -> list[ComprobanteResumen]:
    """Los comprobantes de los estudios del paciente (Emitida o Pendiente)."""
    ids = [e.id for e in estudios.listar_de_paciente(usuario["email"])]
    if not ids:
        return []
    return [
        ComprobanteResumen(estudio_id=f.estudio_id, estado=f.estado, numero=f.numero_completo)
        for f in _facturas(estudios, facturas).listar_de_estudios(ids)
    ]


@router.get("/estudios/{estudio_id}/comprobante")
def descargar_comprobante(
    estudio_id: int,
    usuario: Annotated[dict, Depends(exigir_descarga)],
    estudios: Annotated[RepositorioEstudios, Depends(obtener_repositorio)],
    facturas: Annotated[RepositorioFacturas, Depends(obtener_repositorio_facturas)],
) -> Response:
    """El PDF del comprobante (simulado). Solo el paciente dueño y el administrador general."""
    estudio = estudios.obtener(estudio_id)
    # El estudio de otro paciente se ve igual que uno que no existe.
    if estudio is None or (
        usuario["role"] == Rol.PACIENTE.value and estudio.contacto_paciente != usuario["email"]
    ):
        raise BusinessRuleError("No existe el estudio.", status_code=404)
    factura = _facturas(estudios, facturas).buscar_por_estudio(estudio_id)
    if factura is None:
        raise BusinessRuleError(
            "El estudio no tiene comprobante.", status_code=404, code="sin_comprobante"
        )
    if factura.estado == PENDIENTE:
        raise BusinessRuleError(
            "El comprobante todavía no se pudo emitir: el laboratorio ya fue avisado.",
            status_code=409,
            code="comprobante_pendiente",
        )
    return Response(
        content=documento_pdf(factura, estudio.paciente),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="comprobante-estudio-{estudio_id}.pdf"'
        },
    )
