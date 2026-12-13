"""Validación de la configuración al iniciar."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def _settings(**values) -> Settings:
    # Without the .env file, so the test only sees the values it passes.
    return Settings(_env_file=None, **values)


def test_el_mercadopago_real_exige_la_tasa_del_dolar():
    with pytest.raises(ValidationError, match="MERCADOPAGO_USD_RATE"):
        _settings(integracion_mercadopago="real")


def test_el_mercadopago_real_con_la_tasa_configurada_inicia():
    config = _settings(integracion_mercadopago="real", mercadopago_usd_rate=1200)
    assert config.mercadopago_usd_rate == 1200


def test_el_simulador_no_exige_la_tasa():
    assert _settings(integracion_mercadopago="simulador").mercadopago_usd_rate == 1.0


def test_la_tasa_se_lee_de_la_variable_de_entorno(monkeypatch):
    monkeypatch.setenv("INTEGRACION_MERCADOPAGO", "real")
    monkeypatch.setenv("MERCADOPAGO_USD_RATE", "950")
    assert _settings().mercadopago_usd_rate == 950


def test_sin_la_variable_el_real_no_inicia(monkeypatch):
    monkeypatch.setenv("INTEGRACION_MERCADOPAGO", "real")
    monkeypatch.delenv("MERCADOPAGO_USD_RATE", raising=False)
    with pytest.raises(ValidationError, match="MERCADOPAGO_USD_RATE"):
        _settings()
