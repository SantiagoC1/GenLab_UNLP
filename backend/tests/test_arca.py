"""Adaptador de ARCA: el simulador emite comprobantes de ejemplo y el modo real no existe."""

from datetime import UTC, datetime
from decimal import Decimal

import pytest

from app.integrations.arca import (
    CUIT_EMISOR_EJEMPLO,
    ArcaError,
    ArcaReal,
    ArcaSimulador,
    obtener_arca,
)

AHORA = datetime(2026, 12, 9, 15, 0, tzinfo=UTC)


def test_el_simulador_emite_una_factura_c_de_ejemplo():
    c = ArcaSimulador().emitir_comprobante(7, Decimal("500000"), "ARS", AHORA)
    assert (c.tipo, c.punto_de_venta, c.numero, c.simulado) == ("Factura C", 1, 7, True)
    assert c.numero_completo == "0001-00000007"
    assert len(c.cae) == 14 and c.cae.isdigit()
    assert c.vencimiento_cae.isoformat() == "2026-12-19"
    assert c.cuit_emisor == CUIT_EMISOR_EJEMPLO == "00-00000000-0"


def test_el_mismo_pedido_da_el_mismo_comprobante_y_otro_numero_otro_cae():
    arca = ArcaSimulador()
    primero = arca.emitir_comprobante(7, Decimal("1"), "ARS", AHORA)
    assert arca.emitir_comprobante(7, Decimal("1"), "ARS", AHORA) == primero
    assert arca.emitir_comprobante(8, Decimal("1"), "ARS", AHORA).cae != primero.cae


def test_un_numero_invalido_se_rechaza():
    with pytest.raises(ArcaError):
        ArcaSimulador().emitir_comprobante(0, Decimal("1"), "ARS", AHORA)


def test_el_modo_real_dice_que_no_esta_implementado():
    with pytest.raises(ArcaError, match="no está implementada"):
        ArcaReal().emitir_comprobante(1, Decimal("1"), "ARS", AHORA)


def test_obtener_arca_sigue_la_variable(monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setenv("INTEGRACION_ARCA", "real")
    get_settings.cache_clear()
    try:
        assert isinstance(obtener_arca(), ArcaReal)
        monkeypatch.setenv("INTEGRACION_ARCA", "simulador")
        get_settings.cache_clear()
        assert isinstance(obtener_arca(), ArcaSimulador)
    finally:
        get_settings.cache_clear()
