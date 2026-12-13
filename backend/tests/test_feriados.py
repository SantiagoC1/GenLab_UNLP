"""Feriados nacionales cargados (2026 a 2028) y aviso cuando se consulta un año no cargado."""

import logging
from datetime import date

import pytest

from app.modules.turnos import reglas


@pytest.mark.parametrize(
    "dia",
    [
        date(2027, 2, 8),  # Carnaval
        date(2027, 3, 26),  # Viernes Santo
        date(2027, 6, 21),  # Güemes trasladado
        date(2027, 8, 16),  # San Martín trasladado
        date(2027, 10, 11),  # Diversidad Cultural trasladado
        date(2028, 2, 29),  # Carnaval
        date(2028, 4, 14),  # Viernes Santo
        date(2028, 8, 21),  # San Martín trasladado
        date(2028, 10, 16),  # Diversidad Cultural trasladado
        date(2028, 12, 25),
    ],
)
def test_los_feriados_de_2027_y_2028_no_tienen_turnos(dia):
    assert reglas.es_feriado(dia)
    assert reglas.motivo_sin_turnos(dia) == "Ese día es feriado."
    assert reglas.turnos_del_dia(dia) == []


def test_un_dia_habil_de_2027_tiene_turnos():
    assert reglas.turnos_del_dia(date(2027, 3, 29))  # lunes después de Pascua


def test_los_feriados_trasladables_caen_en_dia_habil_o_fin_de_semana():
    # El traslado siempre deja un lunes (o el día ya era fin de semana).
    for dia in (date(2027, 6, 21), date(2027, 8, 16), date(2027, 10, 11), date(2028, 8, 21)):
        assert dia.weekday() == 0


def test_un_anio_sin_feriados_cargados_avisa_una_sola_vez(caplog):
    reglas._anios_advertidos.discard(2031)
    with caplog.at_level(logging.WARNING, logger=reglas.logger.name):
        assert reglas.es_feriado(date(2031, 1, 1)) is False
        assert reglas.es_feriado(date(2031, 5, 1)) is False
    avisos = [r for r in caplog.records if "2031" in r.getMessage()]
    assert len(avisos) == 1
    assert "not loaded" in avisos[0].getMessage()


def test_un_anio_cargado_no_avisa(caplog):
    with caplog.at_level(logging.WARNING, logger=reglas.logger.name):
        reglas.es_feriado(date(2027, 1, 1))
    assert caplog.records == []
