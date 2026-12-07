"""Tests for persistent daily logistics notifications."""

from datetime import date
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.core.enums import Rol
from app.modules.logistics import notifications
from app.modules.logistics.notifications import (
    LogisticsNotificationService,
    build_daily_event_key,
    build_empty_route_message,
    build_non_business_day_message,
    build_route_available_message,
)


CARRIER_ID = "carrier-1"
CARRIER_EMAIL = "carrier@example.com"
BUSINESS_DAY = date(2026, 12, 3)
ROUTE_ID = 2


@pytest.fixture
def context(monkeypatch):
    notification_service = Mock()

    notification_service.obtener_destinatario.return_value = (
        SimpleNamespace(
            id=CARRIER_ID,
            email=CARRIER_EMAIL,
            rol=Rol.TRANSPORTISTA,
            bloqueado=False,
        )
    )

    notification_service.notify_user.return_value = True

    active_carriers = Mock(
        return_value=[
            {
                "id": CARRIER_ID,
                "province": "Buenos Aires",
            }
        ]
    )

    daily_route = Mock(
        return_value={
            "id": ROUTE_ID,
            "province": "Buenos Aires",
        }
    )

    route_stops = Mock(
        return_value=[
            {
                "lab_id": 2,
                "position": 1,
            }
        ]
    )

    monkeypatch.setattr(
        notifications.repository,
        "get_active_carriers",
        active_carriers,
    )

    monkeypatch.setattr(
        notifications.repository,
        "get_daily_route",
        daily_route,
    )

    monkeypatch.setattr(
        notifications.repository,
        "get_route_stops",
        route_stops,
    )

    return SimpleNamespace(
        service=LogisticsNotificationService(
            notification_service
        ),
        notifications=notification_service,
        active_carriers=active_carriers,
        daily_route=daily_route,
        route_stops=route_stops,
    )


def test_notifies_carrier_with_available_route(context):
    result = context.service.notify_daily_route(
        CARRIER_ID,
        BUSINESS_DAY,
    )

    assert result is True

    context.daily_route.assert_called_once_with(
        CARRIER_ID,
        BUSINESS_DAY,
    )

    context.route_stops.assert_called_once_with(
        ROUTE_ID
    )

    context.notifications.notify_user.assert_called_once_with(
        recipient=CARRIER_EMAIL,
        message=build_route_available_message(
            BUSINESS_DAY
        ),
        event_key=build_daily_event_key(
            BUSINESS_DAY
        ),
    )


def test_notifies_carrier_with_empty_route(context):
    context.route_stops.return_value = []

    result = context.service.notify_daily_route(
        CARRIER_ID,
        BUSINESS_DAY,
    )

    assert result is True

    context.notifications.notify_user.assert_called_once_with(
        recipient=CARRIER_EMAIL,
        message=build_empty_route_message(
            BUSINESS_DAY
        ),
        event_key=build_daily_event_key(
            BUSINESS_DAY
        ),
    )


def test_missing_route_does_not_trigger_notification(context):
    context.daily_route.return_value = None

    with pytest.raises(
        LookupError,
        match="has not been generated",
    ):
        context.service.notify_daily_route(
            CARRIER_ID,
            BUSINESS_DAY,
        )

    context.route_stops.assert_not_called()
    context.notifications.notify_user.assert_not_called()


@pytest.mark.parametrize(
    "non_business_day",
    [
        date(2026, 12, 5),
        date(2026, 12, 6),
        date(2026, 12, 7),
        date(2026, 12, 8),
        date(2026, 12, 25),
    ],
)
def test_notifies_non_business_day(
    context,
    non_business_day,
):
    result = context.service.notify_daily_route(
        CARRIER_ID,
        non_business_day,
    )

    assert result is True

    context.daily_route.assert_not_called()
    context.route_stops.assert_not_called()

    context.notifications.notify_user.assert_called_once_with(
        recipient=CARRIER_EMAIL,
        message=build_non_business_day_message(
            non_business_day
        ),
        event_key=build_daily_event_key(
            non_business_day
        ),
    )


def test_rejects_ineligible_carrier(context):
    context.active_carriers.return_value = []

    with pytest.raises(
        ValueError,
        match="not eligible",
    ):
        context.service.notify_daily_route(
            CARRIER_ID,
            BUSINESS_DAY,
        )

    context.notifications.obtener_destinatario.assert_not_called()
    context.notifications.notify_user.assert_not_called()
    context.daily_route.assert_not_called()


def test_rejects_recipient_with_another_role(context):
    recipient = (
        context.notifications.obtener_destinatario
        .return_value
    )

    recipient.rol = Rol.PACIENTE

    with pytest.raises(
        ValueError,
        match="not a carrier",
    ):
        context.service.notify_daily_route(
            CARRIER_ID,
            BUSINESS_DAY,
        )

    context.notifications.notify_user.assert_not_called()
    context.daily_route.assert_not_called()


def test_does_not_notify_blocked_recipient(context):
    recipient = (
        context.notifications.obtener_destinatario
        .return_value
    )

    recipient.bloqueado = True

    result = context.service.notify_daily_route(
        CARRIER_ID,
        BUSINESS_DAY,
    )

    assert result is False

    context.notifications.notify_user.assert_not_called()
    context.daily_route.assert_not_called()


def test_propagates_unsuccessful_delivery(context):
    context.notifications.notify_user.return_value = False

    result = context.service.notify_daily_route(
        CARRIER_ID,
        BUSINESS_DAY,
    )

    assert result is False


def test_propagates_notification_exception(context):
    context.notifications.notify_user.side_effect = (
        RuntimeError("Notification integration unavailable")
    )

    with pytest.raises(
        RuntimeError,
        match="Notification integration unavailable",
    ):
        context.service.notify_daily_route(
            CARRIER_ID,
            BUSINESS_DAY,
        )


def test_repeated_calls_use_same_event_key(context):
    context.service.notify_daily_route(
        CARRIER_ID,
        BUSINESS_DAY,
    )

    context.service.notify_daily_route(
        CARRIER_ID,
        BUSINESS_DAY,
    )

    calls = context.notifications.notify_user.call_args_list

    assert len(calls) == 2
    assert calls[0] == calls[1]


def test_resolves_current_recipient_email(context):
    recipient = (
        context.notifications.obtener_destinatario
        .return_value
    )

    recipient.email = "updated-carrier@example.com"

    context.service.notify_daily_route(
        CARRIER_ID,
        BUSINESS_DAY,
    )

    context.notifications.notify_user.assert_called_once_with(
        recipient="updated-carrier@example.com",
        message=build_route_available_message(
            BUSINESS_DAY
        ),
        event_key=build_daily_event_key(
            BUSINESS_DAY
        ),
    )


def test_route_lookup_failure_prevents_notification(context):
    context.daily_route.side_effect = RuntimeError(
        "Database unavailable"
    )

    with pytest.raises(
        RuntimeError,
        match="Database unavailable",
    ):
        context.service.notify_daily_route(
            CARRIER_ID,
            BUSINESS_DAY,
        )

    context.notifications.notify_user.assert_not_called()


def test_stop_lookup_failure_prevents_notification(context):
    context.route_stops.side_effect = RuntimeError(
        "Database unavailable"
    )

    with pytest.raises(
        RuntimeError,
        match="Database unavailable",
    ):
        context.service.notify_daily_route(
            CARRIER_ID,
            BUSINESS_DAY,
        )

    context.notifications.notify_user.assert_not_called()