"""Tests for daily logistics notification messages."""

from datetime import date

import pytest

from app.modules.logistics.notifications import (
    build_daily_event_key,
    build_daily_notification_message,
    build_empty_route_message,
    build_non_business_day_message,
    build_route_available_message,
)


ROUTE_DATE = date(2026, 12, 3)


def test_daily_event_key():
    assert build_daily_event_key(ROUTE_DATE) == (
        "logistics-daily-route-2026-12-03"
    )


def test_daily_event_key_is_stable():
    first_key = build_daily_event_key(ROUTE_DATE)
    second_key = build_daily_event_key(ROUTE_DATE)

    assert first_key == second_key


def test_different_dates_have_different_event_keys():
    first_key = build_daily_event_key(
        date(2026, 12, 3)
    )

    second_key = build_daily_event_key(
        date(2026, 12, 4)
    )

    assert first_key != second_key


def test_route_available_message():
    message = build_route_available_message(
        ROUTE_DATE
    )

    assert message == (
        "Su recorrido de recolección correspondiente al "
        "03/12/2026 se encuentra disponible. "
        "Ingrese a GenLab para consultar el orden de los "
        "laboratorios y las muestras que deberá recolectar."
    )


def test_empty_route_message():
    message = build_empty_route_message(
        ROUTE_DATE
    )

    assert message == (
        "No hay muestras pendientes de recolección "
        "en su provincia para el día 03/12/2026."
    )


def test_non_business_day_message():
    message = build_non_business_day_message(
        date(2026, 12, 7)
    )

    assert message == (
        "No se realizarán recolecciones de muestras "
        "durante el día 07/12/2026 "
        "por tratarse de un día no hábil."
    )


def test_selects_available_route_message():
    message = build_daily_notification_message(
        route_date=ROUTE_DATE,
        business_day=True,
        has_stops=True,
    )

    assert message == build_route_available_message(
        ROUTE_DATE
    )


def test_selects_empty_route_message():
    message = build_daily_notification_message(
        route_date=ROUTE_DATE,
        business_day=True,
        has_stops=False,
    )

    assert message == build_empty_route_message(
        ROUTE_DATE
    )


@pytest.mark.parametrize(
    "day",
    [
        date(2026, 12, 5),
        date(2026, 12, 6),
        date(2026, 12, 7),
        date(2026, 12, 8),
        date(2026, 12, 25),
    ],
)
def test_selects_non_business_day_message(day):
    message = build_daily_notification_message(
        route_date=day,
        business_day=False,
    )

    assert message == build_non_business_day_message(
        day
    )


def test_non_business_day_takes_precedence():
    message = build_daily_notification_message(
        route_date=date(2026, 12, 7),
        business_day=False,
        has_stops=True,
    )

    assert message == build_non_business_day_message(
        date(2026, 12, 7)
    )