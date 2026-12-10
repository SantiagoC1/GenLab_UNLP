"""La factura simulada también se emite al confirmar un pago de Mercado Pago."""

from app.core.enums import EstadoEstudio
from app.integrations.arca import obtener_arca
from app.main import app
from app.modules.facturacion.repositorio import (
    PENDIENTE,
    RepositorioFacturasEnMemoria,
    obtener_repositorio_facturas,
)
from app.modules.presupuesto_pago.importes import convertir_a_ars
from tests import test_pago_mercadopago as mp
from tests.test_facturacion import ArcaCaido

confirm = mp.confirm
entorno = mp.entorno  # el mismo entorno que las pruebas de Mercado Pago


def test_un_pago_aprobado_emite_la_factura_en_pesos_con_la_misma_cotizacion(client, entorno):
    facturas = RepositorioFacturasEnMemoria()
    app.dependency_overrides[obtener_repositorio_facturas] = lambda: facturas
    entorno[3].add_payment("1001")

    assert confirm(client).status_code == 200

    factura = facturas.buscar_por_estudio(1)
    assert factura.estado == "Emitida" and factura.simulada
    assert factura.importe == convertir_a_ars(500) and factura.moneda == "ARS"


def test_confirmar_dos_veces_deja_una_sola_factura(client, entorno):
    facturas = RepositorioFacturasEnMemoria()
    app.dependency_overrides[obtener_repositorio_facturas] = lambda: facturas
    entorno[3].add_payment("1001")

    confirm(client)
    confirm(client)

    assert len(facturas.listar_de_estudios([1])) == 1


def test_si_arca_falla_el_pago_de_mercado_pago_queda_aprobado(client, entorno):
    facturas = RepositorioFacturasEnMemoria()
    app.dependency_overrides[obtener_repositorio_facturas] = lambda: facturas
    app.dependency_overrides[obtener_arca] = ArcaCaido
    entorno[3].add_payment("1001")

    respuesta = confirm(client)

    assert respuesta.status_code == 200
    assert respuesta.json()["resultado"] == "aprobado"
    assert entorno[0].obtener(1).estado == EstadoEstudio.PAGADO
    assert facturas.buscar_por_estudio(1).estado == PENDIENTE


def test_un_pago_pendiente_o_rechazado_no_factura(client, entorno):
    facturas = RepositorioFacturasEnMemoria()
    app.dependency_overrides[obtener_repositorio_facturas] = lambda: facturas
    entorno[3].add_payment("1001", status="pending", detail="pending_waiting_payment")

    confirm(client)

    assert facturas.buscar_por_estudio(1) is None
