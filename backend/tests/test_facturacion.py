"""Factura simulada de ARCA: se emite al confirmar un pago, una por pago, y el pago no depende de ella."""

from datetime import UTC, datetime

import pytest

from app.core.config import get_settings
from app.core.enums import EstadoEstudio, Rol
from app.integrations.arca import ArcaError, ArcaIntegracion, ArcaSimulador, obtener_arca
from app.integrations.avisos import obtener_avisos
from app.integrations.cupones import CuponesSimulador, obtener_cupones
from app.main import app
from app.modules.cupones.repositorio import obtener_repositorio as obtener_repositorio_cupones
from app.modules.cupones.repositorio_memoria import RepositorioCuponesEnMemoria
from app.modules.facturacion.repositorio import (
    PENDIENTE,
    RepositorioFacturasEnMemoria,
    obtener_repositorio_facturas,
)
from app.modules.presupuesto_pago.repositorio import obtener_repositorio
from app.modules.presupuesto_pago.repositorio_memoria import RepositorioEstudiosEnMemoria
from tests.fakes import AvisosEspia

LUCIA = "lucia.fernandez@example.com"
MARTIN = "martin.gomez@example.com"
PAGO = "/presupuesto_pago/mis-estudios/1/pago"
COMPROBANTE = "/facturacion/estudios/1/comprobante"


class AvisosDeRol(AvisosEspia):
    def __init__(self):
        super().__init__()
        self.a_roles: list[tuple[str, str, int, str | None]] = []

    def notify_role(self, role, message, study_id, event_key=None):
        self.a_roles.append((role, message, study_id, event_key))
        return True


class ArcaCaido(ArcaIntegracion):
    def emitir_comprobante(self, numero, importe, moneda, fecha):
        raise ArcaError("ARCA no responde")


@pytest.fixture
def entorno(login_as):
    estudios = RepositorioEstudiosEnMemoria()
    estudios.guardar_presupuesto(1, 500, datetime.now(UTC))
    estudios.guardar_presupuesto(2, 500, datetime.now(UTC))
    facturas = RepositorioFacturasEnMemoria()
    avisos = AvisosDeRol()
    app.dependency_overrides[obtener_repositorio] = lambda: estudios
    app.dependency_overrides[obtener_repositorio_facturas] = lambda: facturas
    app.dependency_overrides[obtener_repositorio_cupones] = RepositorioCuponesEnMemoria
    app.dependency_overrides[obtener_cupones] = CuponesSimulador
    app.dependency_overrides[obtener_avisos] = lambda: avisos
    app.dependency_overrides[obtener_arca] = ArcaSimulador
    login_as(Rol.PACIENTE, email=LUCIA)
    yield estudios, facturas, avisos
    get_settings.cache_clear()


def pagar(client, estudio=1):
    return client.post(
        f"/presupuesto_pago/mis-estudios/{estudio}/pago", json={"metodo": "tarjeta_credito"}
    )


def test_al_pagar_se_emite_una_factura_con_cae(client, entorno):
    _, facturas, _ = entorno
    assert pagar(client).status_code == 201
    factura = facturas.buscar_por_estudio(1)
    assert factura.estado == "Emitida" and factura.simulada is True
    assert len(factura.cae) == 14 and factura.numero_completo == "0001-00000001"
    assert factura.importe > 0 and factura.moneda == "ARS"


def test_un_pago_una_factura_aunque_se_pida_dos_veces(entorno):
    from app.modules.facturacion.servicio import FacturacionServicio

    _, facturas, avisos = entorno
    servicio = FacturacionServicio(facturas, ArcaSimulador(), avisos)
    ahora = datetime.now(UTC)
    primera = servicio.facturar_pago(1, 7, 500, ahora)
    segunda = servicio.facturar_pago(1, 7, 500, ahora)
    assert primera == segunda
    assert len(facturas.listar_de_estudios([1])) == 1


def test_un_pago_en_cero_no_genera_factura(entorno):
    from app.modules.facturacion.servicio import FacturacionServicio

    _, facturas, avisos = entorno
    assert (
        FacturacionServicio(facturas, ArcaSimulador(), avisos).facturar_pago(
            1, 3, 0, datetime.now(UTC)
        )
        is None
    )
    assert facturas.listar_de_estudios([1]) == []


def test_si_arca_falla_el_pago_no_se_revierte_y_se_avisa(client, entorno, audit_entries):
    estudios, facturas, avisos = entorno
    app.dependency_overrides[obtener_arca] = ArcaCaido
    respuesta = pagar(client)
    assert respuesta.status_code == 201
    assert estudios.obtener(1).estado == EstadoEstudio.PAGADO
    factura = facturas.buscar_por_estudio(1)
    assert factura.estado == PENDIENTE and factura.cae is None
    assert "ARCA no responde" in factura.error
    assert len(avisos.a_roles) == 1
    rol, mensaje, estudio, clave = avisos.a_roles[0]
    assert (rol, estudio) == ("administrativo_laboratorio", 1)
    assert "factura" in mensaje and clave.startswith("invoice-pending-")
    assert any(e["details"].get("cambio") == "factura_pendiente" for e in audit_entries)


def test_un_pendiente_se_emite_al_reintentar(entorno):
    from app.modules.facturacion.servicio import FacturacionServicio

    _, facturas, avisos = entorno
    ahora = datetime.now(UTC)
    FacturacionServicio(facturas, ArcaCaido(), avisos).facturar_pago(1, 9, 500, ahora)
    assert facturas.buscar_por_pago(9).estado == PENDIENTE
    FacturacionServicio(facturas, ArcaSimulador(), avisos).facturar_pago(1, 9, 500, ahora)
    assert facturas.buscar_por_pago(9).estado == "Emitida"


def test_si_la_base_de_facturas_falla_el_pago_igual_queda(client, entorno):
    estudios, facturas, _ = entorno

    def roto(*_):
        raise RuntimeError("base caída")

    facturas.buscar_por_pago = roto
    assert pagar(client).status_code == 201
    assert estudios.obtener(1).estado == EstadoEstudio.PAGADO


def test_el_paciente_dueno_descarga_el_pdf_con_la_leyenda(client, entorno):
    pagar(client)
    respuesta = client.get(COMPROBANTE)
    assert respuesta.status_code == 200
    assert respuesta.headers["content-type"] == "application/pdf"
    assert respuesta.content.startswith(b"%PDF-")
    assert b"COMPROBANTE SIMULADO, SIN VALIDEZ FISCAL" in respuesta.content


def test_otro_paciente_no_puede_descargarlo(client, entorno, login_as):
    pagar(client)
    login_as(Rol.PACIENTE, email=MARTIN)
    assert client.get(COMPROBANTE).status_code == 404


def test_el_administrador_general_puede_descargarlo(client, entorno, login_as):
    pagar(client)
    login_as(Rol.ADMINISTRADOR_GENERAL)
    assert client.get(COMPROBANTE).status_code == 200


@pytest.mark.parametrize(
    "rol", [Rol.ADMINISTRATIVO_LABORATORIO, Rol.MEDICO_TRATANTE, Rol.GERENTE_MEDICO]
)
def test_los_demas_roles_no_pueden(client, entorno, login_as, rol):
    pagar(client)
    login_as(rol)
    assert client.get(COMPROBANTE).status_code == 403


def test_sin_sesion_no_se_descarga(client, entorno):
    app.dependency_overrides.clear()
    assert client.get(COMPROBANTE).status_code in (401, 403)


def test_sin_pago_no_hay_comprobante(client, entorno):
    respuesta = client.get(COMPROBANTE)
    assert respuesta.status_code == 404 and respuesta.json()["code"] == "sin_comprobante"


def test_con_la_factura_pendiente_responde_409(client, entorno):
    app.dependency_overrides[obtener_arca] = ArcaCaido
    pagar(client)
    respuesta = client.get(COMPROBANTE)
    assert respuesta.status_code == 409 and respuesta.json()["code"] == "comprobante_pendiente"


def test_mis_comprobantes_lista_solo_los_propios(client, entorno, login_as):
    pagar(client)
    assert client.get("/facturacion/mis-comprobantes").json() == [
        {"estudio_id": 1, "estado": "Emitida", "numero": "0001-00000001"}
    ]
    login_as(Rol.PACIENTE, email=MARTIN)
    assert client.get("/facturacion/mis-comprobantes").json() == []


def test_el_modo_real_deja_la_factura_pendiente_sin_romper_el_pago(client, entorno, monkeypatch):
    estudios, facturas, _ = entorno
    monkeypatch.setenv("INTEGRACION_ARCA", "real")
    get_settings.cache_clear()
    app.dependency_overrides.pop(obtener_arca)
    assert pagar(client).status_code == 201
    assert facturas.buscar_por_estudio(1).estado == PENDIENTE
    assert "no está implementada" in facturas.buscar_por_estudio(1).error
