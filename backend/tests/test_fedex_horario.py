"""Horario de los retiros de FedEx: de 9:00 a 17:59, días hábiles (escenario 31)."""

from datetime import datetime

import pytest

from app.core.errors import BusinessRuleError
from app.modules.logistics.service import ARG, validate_fedex_pickup_date

AHORA = datetime(2026, 12, 9, 10, 0, tzinfo=ARG)


def _retiro(hora: int, minuto: int, dia: int = 29, mes: int = 3, anio: int = 2027) -> datetime:
    return datetime(anio, mes, dia, hora, minuto, tzinfo=ARG)  # lunes 29/3/2027


@pytest.mark.parametrize("hora,minuto", [(9, 0), (12, 30), (17, 59)])
def test_acepta_los_horarios_de_9_a_17_59(hora, minuto):
    assert validate_fedex_pickup_date(_retiro(hora, minuto), AHORA).hour == hora


@pytest.mark.parametrize("hora,minuto", [(18, 0), (18, 1), (8, 59), (23, 0)])
def test_rechaza_las_18_y_los_horarios_fuera_de_rango(hora, minuto):
    with pytest.raises(BusinessRuleError) as error:
        validate_fedex_pickup_date(_retiro(hora, minuto), AHORA)
    assert error.value.code == "invalid_pickup_time"


def test_rechaza_un_feriado_aunque_el_horario_sea_valido():
    with pytest.raises(BusinessRuleError) as error:
        validate_fedex_pickup_date(_retiro(10, 0, dia=26, mes=3), AHORA)  # Viernes Santo 2027
    assert error.value.code == "invalid_pickup_business_day"
