from datetime import date, datetime
from unittest.mock import Mock

import pytest

from app.core.errors import BusinessRuleError
from app.modules.logistics import service
from app.modules.logistics.schemas import PickupResponse


CARRIER_ID = "test-carrier"
ROUTE_DATE = date(2026, 12, 3)
LABORATORY_ID = 2

PICKUP_RESULT = {
    "laboratory_id": LABORATORY_ID,
    "picked_up_at": "2026-12-03T15:00:00+00:00",
    "status": "Completed",
}


@pytest.fixture
def repository():
    instance = Mock()
    instance.register_pickup.return_value = PICKUP_RESULT.copy()
    return instance


def register_pickup(repository):
    return service.register_pickup(
        carrier_id=CARRIER_ID,
        route_date=ROUTE_DATE,
        laboratory_id=LABORATORY_ID,
        repository=repository,
    )


def test_service_delegates_pickup_to_repository(repository):
    register_pickup(repository)

    repository.register_pickup.assert_called_once_with(
        carrier_id=CARRIER_ID,
        route_date=ROUTE_DATE,
        laboratory_id=LABORATORY_ID,
    )


def test_service_returns_validated_pickup_response(repository):
    result = register_pickup(repository)

    assert isinstance(result, PickupResponse)
    assert result.laboratory_id == LABORATORY_ID
    assert result.status == "Completed"

    assert result.picked_up_at == datetime.fromisoformat(
        PICKUP_RESULT["picked_up_at"]
    )


def test_service_preserves_repository_business_errors(repository):
    original_error = BusinessRuleError(
        "Pickup already confirmed",
        status_code=409,
        code="pickup_already_confirmed",
    )

    repository.register_pickup.side_effect = original_error

    with pytest.raises(BusinessRuleError) as captured:
        register_pickup(repository)

    assert captured.value is original_error


@pytest.mark.parametrize(
    "invalid_response",
    [
        {},
        None,
        {
            "laboratory_id": 2,
            "status": "Completed",
        },
        {
            "laboratory_id": 2,
            "picked_up_at": "invalid-date",
            "status": "Completed",
        },
        {
            "laboratory_id": 2,
            "picked_up_at": PICKUP_RESULT["picked_up_at"],
            "status": "Pending",
        },
        {
            "laboratory_id": 0,
            "picked_up_at": PICKUP_RESULT["picked_up_at"],
            "status": "Completed",
        },
        {
            "laboratory_id": -1,
            "picked_up_at": PICKUP_RESULT["picked_up_at"],
            "status": "Completed",
        },
        {
            "laboratory_id": 999,
            "picked_up_at": PICKUP_RESULT["picked_up_at"],
            "status": "Completed",
        },
    ],
)
def test_service_rejects_invalid_pickup_responses(
    repository,
    invalid_response,
):
    repository.register_pickup.return_value = invalid_response

    with pytest.raises(BusinessRuleError) as captured:
        register_pickup(repository)

    assert captured.value.status_code == 500
    assert captured.value.code == "pickup_persistence_error"


def test_service_uses_real_repository_by_default(monkeypatch):
    from app.modules.logistics import repository as real_repository

    register_mock = Mock(return_value=PICKUP_RESULT.copy())

    monkeypatch.setattr(
        real_repository,
        "register_pickup",
        register_mock,
    )

    result = service.register_pickup(
        carrier_id=CARRIER_ID,
        route_date=ROUTE_DATE,
        laboratory_id=LABORATORY_ID,
    )

    register_mock.assert_called_once_with(
        carrier_id=CARRIER_ID,
        route_date=ROUTE_DATE,
        laboratory_id=LABORATORY_ID,
    )

    assert result.status == "Completed"