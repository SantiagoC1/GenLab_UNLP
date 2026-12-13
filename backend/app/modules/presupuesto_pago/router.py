from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import Response

from app.core.enums import Rol
from app.core.security import require_role
from app.integrations.arca import ArcaIntegracion, obtener_arca
from app.integrations.avisos import AvisosIntegracion, obtener_avisos
from app.integrations.cupones import CuponesIntegracion, obtener_cupones
from app.integrations.mercadopago import MercadoPagoIntegracion, obtener_mercadopago
from app.integrations.obras_sociales import ObrasSocialesIntegracion, obtener_obras_sociales
from app.modules.avisos.servicio import build_study_notifications
from app.modules.cupones.repositorio import RepositorioCupones
from app.modules.cupones.repositorio import obtener_repositorio as obtener_repositorio_cupones
from app.modules.facturacion.repositorio import (
    RepositorioFacturas,
    facturas_de_desarrollo,
    obtener_repositorio_facturas,
)
from app.modules.facturacion.servicio import FacturacionServicio
from app.modules.presupuesto_pago.autorizacion import AutorizacionServicio
from app.modules.presupuesto_pago.importes import importe_ars, total_pagado_ars
from app.modules.presupuesto_pago.mercadopago import MercadoPagoConfig, MercadoPagoServicio
from app.modules.presupuesto_pago.paciente import PacienteServicio, pago_simulado_disponible
from app.modules.presupuesto_pago.repositorio import RepositorioEstudios, obtener_repositorio
from app.modules.presupuesto_pago.repositorio_supabase import (
    RepositorioEstudiosSupabase,
)
from app.modules.presupuesto_pago.schemas import (
    AplicarCuponEntrada,
    AsientoFinancieroSalida,
    AutorizacionPendienteSalida,
    AutorizacionRegistradaSalida,
    CheckoutSalida,
    CondicionesPagoSalida,
    ConfirmacionPagoSalida,
    ConfirmarPagoMercadoPagoEntrada,
    CuponAplicadoSalida,
    DemandaEnviadaSalida,
    DetalleEstudioSalida,
    ElegirCoberturaEntrada,
    EstadoSolicitudSalida,
    EstudioDelPacienteSalida,
    EstudioPendienteSalida,
    ModoDePagoSalida,
    ObraSocialSalida,
    PagarEntrada,
    PagoSalida,
    PresupuestoEmitidoSalida,
    RespuestaObraSocialEntrada,
)
from app.modules.presupuesto_pago.servicio import PresupuestoServicio

# Solo el administrativo del laboratorio opera los presupuestos.
exigir_administrativo = require_role(Rol.ADMINISTRATIVO_LABORATORIO)


administrativo = [Depends(exigir_administrativo)]
UsuarioAdministrativo = Annotated[dict, Depends(exigir_administrativo)]

# Cobertura, pago y demanda: el paciente, sobre sus propios estudios.
exigir_paciente = require_role(Rol.PACIENTE)
UsuarioPaciente = Annotated[dict, Depends(exigir_paciente)]


def obtener_servicio(
    repositorio: Annotated[RepositorioEstudios, Depends(obtener_repositorio)],
    avisos: Annotated[AvisosIntegracion, Depends(obtener_avisos)],
) -> PresupuestoServicio:
    if isinstance(repositorio, RepositorioEstudiosSupabase):
        avisos = build_study_notifications(avisos)

    return PresupuestoServicio(repositorio, avisos)


Servicio = Annotated[PresupuestoServicio, Depends(obtener_servicio)]


def obtener_servicio_paciente(
    repositorio: Annotated[RepositorioEstudios, Depends(obtener_repositorio)],
    obras_sociales: Annotated[ObrasSocialesIntegracion, Depends(obtener_obras_sociales)],
    avisos: Annotated[AvisosIntegracion, Depends(obtener_avisos)],
    cupones: Annotated[CuponesIntegracion, Depends(obtener_cupones)],
    repositorio_cupones: Annotated[
        RepositorioCupones,
        Depends(obtener_repositorio_cupones),
    ],
    facturas: Annotated[RepositorioFacturas, Depends(obtener_repositorio_facturas)],
    arca: Annotated[ArcaIntegracion, Depends(obtener_arca)],
) -> PacienteServicio:
    if isinstance(repositorio, RepositorioEstudiosSupabase):
        avisos = build_study_notifications(avisos)
    else:
        # Sin base (DEV_AUTH o pruebas) las facturas tampoco van a la base.
        facturas = facturas_de_desarrollo(facturas)

    return PacienteServicio(
        repositorio,
        obras_sociales,
        avisos,
        cupones,
        repositorio_cupones,
        FacturacionServicio(facturas, arca, avisos),
    )


ServicioPaciente = Annotated[PacienteServicio, Depends(obtener_servicio_paciente)]


def obtener_config_mercadopago() -> MercadoPagoConfig:
    return MercadoPagoConfig.from_settings()


def obtener_servicio_mercadopago(
    paciente: ServicioPaciente,
    cliente: Annotated[MercadoPagoIntegracion, Depends(obtener_mercadopago)],
    config: Annotated[MercadoPagoConfig, Depends(obtener_config_mercadopago)],
) -> MercadoPagoServicio:
    return MercadoPagoServicio(paciente, cliente, config)


ServicioMercadoPago = Annotated[MercadoPagoServicio, Depends(obtener_servicio_mercadopago)]


def obtener_servicio_autorizacion(
    repositorio: Annotated[
        RepositorioEstudios,
        Depends(obtener_repositorio),
    ],
    avisos: Annotated[
        AvisosIntegracion,
        Depends(obtener_avisos),
    ],
    obras_sociales: Annotated[
        ObrasSocialesIntegracion,
        Depends(obtener_obras_sociales),
    ],
) -> AutorizacionServicio:
    if isinstance(repositorio, RepositorioEstudiosSupabase):
        avisos = build_study_notifications(avisos)

    return AutorizacionServicio(
        repositorio,
        avisos,
        obras_sociales,
    )


ServicioAutorizacion = Annotated[AutorizacionServicio, Depends(obtener_servicio_autorizacion)]

# M4. Presupuesto, cobertura y pago
router = APIRouter(prefix="/presupuesto_pago", tags=["presupuesto_pago"])


@router.get("/ping")
def ping() -> dict[str, str]:
    """Prueba de humo del router. Se borra cuando el paquete tenga endpoints reales."""
    return {"modulo": "presupuesto_pago"}


@router.get("/estudios-pendientes", dependencies=administrativo)
def listar_estudios_pendientes(
    servicio: Servicio,
) -> list[EstudioPendienteSalida]:
    """Bandeja: estudios Creados sin presupuesto."""
    return servicio.listar_pendientes()


@router.get("/estudios/{estudio_id}", dependencies=administrativo)
def ver_detalle_del_estudio(estudio_id: int, servicio: Servicio) -> DetalleEstudioSalida:
    """Lista de genes del estudio e importe calculado con la tarifa fija."""
    return servicio.detalle(estudio_id)


@router.post("/estudios/{estudio_id}/presupuesto", status_code=201)
def emitir_presupuesto(
    estudio_id: int, usuario: UsuarioAdministrativo, servicio: Servicio
) -> PresupuestoEmitidoSalida:
    """Publica el presupuesto y avisa al paciente. El importe no se recibe: lo fija la tarifa."""
    return servicio.emitir(estudio_id, usuario["id"])


@router.get("/mis-estudios")
def listar_mis_estudios(
    usuario: UsuarioPaciente, servicio: ServicioPaciente
) -> list[EstudioDelPacienteSalida]:
    """Los estudios del paciente con su presupuesto, su estado y su cobertura."""
    return servicio.listar_estudios(usuario["email"])


@router.get("/obras-sociales", dependencies=[Depends(exigir_paciente)])
def listar_obras_sociales(
    servicio: ServicioPaciente, buscar: Annotated[str | None, Query(max_length=100)] = None
) -> list[ObraSocialSalida]:
    """Lista de obras sociales con su id y su porcentaje de cobertura (módulo adicional 6)."""
    return servicio.listar_obras_sociales(buscar)


@router.post("/mis-estudios/{estudio_id}/cobertura", status_code=201)
def elegir_cobertura(
    estudio_id: int,
    datos: ElegirCoberturaEntrada,
    usuario: UsuarioPaciente,
    servicio: ServicioPaciente,
) -> EstudioDelPacienteSalida:
    """Deja el estudio a la espera de la autorización de la obra social."""
    return servicio.elegir_cobertura(
        usuario["email"], estudio_id, datos.obra_social, datos.obra_social_id, usuario["id"]
    )


@router.get("/modo-de-pago", dependencies=[Depends(exigir_paciente)])
def ver_modo_de_pago() -> ModoDePagoSalida:
    """Si el pago simulado está disponible (solo con el simulador de Mercado Pago)."""
    return ModoDePagoSalida(pago_simulado_disponible=pago_simulado_disponible())


@router.post("/mis-estudios/{estudio_id}/pago", status_code=201)
def pagar_estudio(
    estudio_id: int, datos: PagarEntrada, usuario: UsuarioPaciente, servicio: ServicioPaciente
) -> PagoSalida:
    """Pago particular simulado: asienta el pago y pasa el estudio a Pagado.

    Con Mercado Pago real se rechaza (409), salvo que el cupón deje el importe en cero."""
    return servicio.pagar(usuario["email"], estudio_id, datos.metodo, usuario["id"])


@router.get("/registro-financiero", dependencies=administrativo)
def ver_registro_financiero(
    repositorio: Annotated[RepositorioEstudios, Depends(obtener_repositorio)],
) -> list[AsientoFinancieroSalida]:
    """Todas las operaciones asentadas: importe, paciente, estudio, método, fecha y cupón."""
    return [
        AsientoFinancieroSalida(
            **vars(a),
            importe_ars=importe_ars(a.importe_usd),
            total_pagado_ars=total_pagado_ars(a.importe_usd, a.cuotas, a.valor_cuota),
        )
        for a in repositorio.listar_asientos()
    ]


@router.get("/mis-estudios/{estudio_id}/pago-mercadopago")
def ver_condiciones_del_pago_mercadopago(
    estudio_id: int, usuario: UsuarioPaciente, servicio: ServicioMercadoPago
) -> CondicionesPagoSalida:
    """Cuánto se cobraría (moneda, importe y cuotas máximas), sin crear nada en Mercado Pago."""
    return servicio.condiciones(usuario["email"], estudio_id)


@router.post("/mis-estudios/{estudio_id}/pago-mercadopago", status_code=201)
def crear_pago_mercadopago(
    estudio_id: int, usuario: UsuarioPaciente, servicio: ServicioMercadoPago
) -> CheckoutSalida:
    """Crea el cobro en Mercado Pago (con el cupón aplicado) y devuelve a dónde ir a pagar."""
    return servicio.crear_checkout(usuario["email"], estudio_id)


@router.post("/pago-mercadopago/confirmar")
def confirmar_pago_mercadopago(
    datos: ConfirmarPagoMercadoPagoEntrada,
    usuario: UsuarioPaciente,
    servicio: ServicioMercadoPago,
) -> ConfirmacionPagoSalida:
    """Al volver de Mercado Pago: consulta el pago, lo valida y, si está aprobado, lo registra.

    Confirmar dos veces el mismo pago devuelve el mismo resultado sin repetir nada.
    """
    return servicio.confirmar(usuario["email"], datos.payment_id, usuario["id"])


@router.post("/mis-estudios/{estudio_id}/pago-mercadopago/consultar")
def consultar_pago_mercadopago(
    estudio_id: int, usuario: UsuarioPaciente, servicio: ServicioMercadoPago
) -> ConfirmacionPagoSalida:
    """ "Ya pagué": busca el pago del estudio en Mercado Pago por su referencia y lo confirma.

    Sirve cuando Mercado Pago no devuelve al paciente a la plataforma (en desarrollo local descarta
    las back_urls). Si todavía no hay pago, devuelve `resultado: "sin_pago"` y no registra nada.
    """
    return servicio.consultar(usuario["email"], estudio_id, usuario["id"])


@router.post("/mis-estudios/{estudio_id}/cupon")
def aplicar_cupon(
    estudio_id: int,
    datos: AplicarCuponEntrada,
    usuario: UsuarioPaciente,
    servicio: ServicioPaciente,
) -> CuponAplicadoSalida:
    """Consulta al módulo de cupones si está Vigente y devuelve el nuevo importe."""
    return servicio.aplicar_cupon(usuario["email"], estudio_id, datos.codigo, usuario["id"])


@router.post("/mis-estudios/{estudio_id}/cupon-pdf")
async def aplicar_cupon_con_pdf(
    estudio_id: int,
    request: Request,
    usuario: UsuarioPaciente,
    servicio: ServicioPaciente,
) -> CuponAplicadoSalida:
    """Igual que el anterior, pero adjuntando el PDF del cupón (cuerpo `application/pdf`)."""
    return servicio.aplicar_cupon_con_pdf(
        usuario["email"], estudio_id, await request.body(), usuario["id"]
    )


@router.delete("/mis-estudios/{estudio_id}/cupon")
def quitar_cupon(
    estudio_id: int, usuario: UsuarioPaciente, servicio: ServicioPaciente
) -> EstudioDelPacienteSalida:
    """Vuelve al importe original."""
    return servicio.quitar_cupon(usuario["email"], estudio_id, usuario["id"])


@router.get("/autorizaciones-pendientes", dependencies=administrativo)
def listar_autorizaciones_pendientes(
    servicio: ServicioAutorizacion,
) -> list[AutorizacionPendienteSalida]:
    """Bandeja: estudios con la autorización de la obra social pendiente."""
    return servicio.listar_pendientes()


@router.post("/estudios/{estudio_id}/autorizacion")
def registrar_autorizacion(
    estudio_id: int,
    datos: RespuestaObraSocialEntrada,
    usuario: UsuarioAdministrativo,
    servicio: ServicioAutorizacion,
) -> AutorizacionRegistradaSalida:
    """Registra la respuesta de la obra social (Autorizado o Rechazado con motivo)."""
    return servicio.registrar_respuesta(
        estudio_id, datos.resultado, datos.motivo, usuario["id"], datos.porcentaje
    )


@router.post("/estudios/{estudio_id}/autorizacion/actualizar-estado")
def actualizar_estado_de_la_solicitud(
    estudio_id: int, usuario: UsuarioAdministrativo, servicio: ServicioAutorizacion
) -> EstadoSolicitudSalida:
    """Consulta al módulo de obras sociales el estado de la solicitud y, si la obra social ya
    respondió, lo registra en el estudio."""
    return servicio.actualizar_estado(estudio_id, usuario["id"])


@router.post("/mis-estudios/{estudio_id}/demanda", status_code=201)
async def enviar_demanda(
    estudio_id: int,
    request: Request,
    usuario: UsuarioPaciente,
    servicio: ServicioPaciente,
    nombre_archivo: Annotated[str | None, Header(alias="X-Nombre-Archivo")] = None,
) -> DemandaEnviadaSalida:
    """Adjunta el PDF de la demanda (cuerpo `application/pdf`) para pedir la reautorización."""
    return servicio.enviar_demanda(
        usuario["email"], estudio_id, await request.body(), nombre_archivo, usuario["id"]
    )


@router.get("/estudios/{estudio_id}/demanda", dependencies=administrativo)
def descargar_demanda(estudio_id: int, servicio: ServicioAutorizacion) -> Response:
    """El administrativo descarga la demanda antes de registrar la nueva respuesta."""
    nombre, contenido = servicio.descargar_demanda(estudio_id)
    return Response(
        contenido,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="demanda-estudio-{estudio_id}.pdf"'},
    )
