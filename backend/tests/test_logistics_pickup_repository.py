from datetime import date
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest
from postgrest.exceptions import APIError

from app.core.errors import BusinessRuleError
from app.modules.logistics import repository
from app.modules.logistics.errors import PICKUP_ERRORS


CARRIER_ID = "test-carrier"
ROUTE_DATE = date(2026, 12, 3)
LABORATORY_ID = 2

PICKUP_RESULT = {
    "laboratory_id": LABORATORY_ID,
    "picked_up_at": "2026-12-03T15:00:00+00:00",
    "status": "Completed",
}


@pytest.fixture
def database(monkeypatch):
    client = Mock()

    monkeypatch.setattr(
        repository,
        "supabase_admin",
        client,
    )

    return client


def register_pickup():
    return repository.register_pickup(
        carrier_id=CARRIER_ID,
        route_date=ROUTE_DATE,
        laboratory_id=LABORATORY_ID,
    )


def test_pickup_calls_atomic_rpc(database):
    database.rpc.return_value.execute.return_value = (
        SimpleNamespace(data=PICKUP_RESULT)
    )

    result = register_pickup()

    database.rpc.assert_called_once_with(
        "register_route_pickup",
        {
            "p_carrier_id": CARRIER_ID,
            "p_day": ROUTE_DATE.isoformat(),
            "p_lab_id": LABORATORY_ID,
        },
    )

    database.rpc.return_value.execute.assert_called_once()

    assert result == PICKUP_RESULT


def test_pickup_does_not_update_tables_directly(database):
    database.rpc.return_value.execute.return_value = (
        SimpleNamespace(data=PICKUP_RESULT)
    )

    register_pickup()

    database.table.assert_not_called()


@pytest.mark.parametrize(
    "database_message,error_definition",
    list(PICKUP_ERRORS.items()),
)
def test_known_database_errors_are_translated(
    database,
    database_message,
    error_definition,
):
    status_code, error_code, user_message = error_definition

    database.rpc.return_value.execute.side_effect = APIError(
        {
            "code": "P0001",
            "message": database_message,
            "details": None,
            "hint": None,
        }
    )

    with pytest.raises(BusinessRuleError) as captured:
        register_pickup()

    assert captured.value.status_code == status_code
    assert captured.value.code == error_code
    assert captured.value.message == user_message


@pytest.mark.parametrize(
    "database_message,error_code",
    [
        (
            "Study is not ready for pickup: 75",
            "study_not_ready_for_pickup",
        ),
        (
            "Invalid sample appointment: 46",
            "invalid_sample_appointment",
        ),
        (
            "Sample already collected or reassigned: 46",
            "sample_already_collected_or_reassigned",
        ),
        (
            "Sample appointment has been superseded: 46",
            "sample_appointment_superseded",
        ),
        (
            "Sample has been superseded: 46",
            "sample_superseded",
        ),
        (
            "Study has unresolved resampling: 75",
            "unresolved_resampling",
        ),
        (
            "Sample is incompatible with resampling: 46",
            "sample_incompatible_with_resampling",
        ),
        (
            "Concurrent study state change: 75",
            "concurrent_study_state_change",
        ),
    ],
)
def test_database_errors_with_identifiers_are_translated(
    database,
    database_message,
    error_code,
):
    database.rpc.return_value.execute.side_effect = APIError(
        {
            "code": "P0001",
            "message": database_message,
            "details": None,
            "hint": None,
        }
    )

    with pytest.raises(BusinessRuleError) as captured:
        register_pickup()

    assert captured.value.status_code == 409
    assert captured.value.code == error_code


@pytest.mark.parametrize(
    "database_code,database_message",
    [
        ("P0001", "Unknown database error"),
        ("23503", "Foreign key violation"),
        ("42501", "Permission denied"),
        ("PGRST202", "Function not found"),
        ("23505", "Unique constraint violation"),
    ],
)
def test_unexpected_database_errors_are_not_exposed(
    database,
    database_code,
    database_message,
):
    database.rpc.return_value.execute.side_effect = APIError(
        {
            "code": database_code,
            "message": database_message,
            "details": "Internal database details",
            "hint": None,
        }
    )

    with pytest.raises(BusinessRuleError) as captured:
        register_pickup()

    assert captured.value.status_code == 500
    assert captured.value.code == "pickup_persistence_error"
    assert database_message not in captured.value.message
    assert "Internal database details" not in captured.value.message


@pytest.mark.parametrize(
    "request_error",
    [
        httpx.ConnectError("Connection failed"),
        httpx.ReadTimeout("Request timed out"),
        httpx.WriteTimeout("Request timed out"),
    ],
)
def test_connection_errors_do_not_trigger_automatic_retries(
    database,
    request_error,
):
    database.rpc.return_value.execute.side_effect = request_error

    with pytest.raises(BusinessRuleError) as captured:
        register_pickup()

    assert captured.value.status_code == 500
    assert captured.value.code == "pickup_persistence_error"

    database.rpc.assert_called_once()
    database.rpc.return_value.execute.assert_called_once()


@pytest.mark.parametrize(
    "invalid_response",
    [
        None,
        [],
        [PICKUP_RESULT],
        "Completed",
        True,
        1,
    ],
)
def test_invalid_database_response_is_rejected(
    database,
    invalid_response,
):
    database.rpc.return_value.execute.return_value = (
        SimpleNamespace(data=invalid_response)
    )

    with pytest.raises(BusinessRuleError) as captured:
        register_pickup()

    assert captured.value.status_code == 500
    assert captured.value.code == "pickup_persistence_error"