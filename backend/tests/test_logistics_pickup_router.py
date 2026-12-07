"""HTTP endpoint tests for carrier sample pickups."""

from datetime import date, datetime
from unittest.mock import Mock

import pytest

from app.core.enums import Rol
from app.core.errors import BusinessRuleError
from app.modules.logistics import repository


CARRIER_ID = "session-carrier"
OTHER_CARRIER_ID = "other-carrier"

ROUTE_DATE = date(2026, 12, 3)
LABORATORY_ID = 2

ENDPOINT = (
    f"/logistics/daily-route/stops/{LABORATORY_ID}/pickup"
)

PICKUP_RESULT = {
    "laboratory_id": LABORATORY_ID,
    "picked_up_at": "2026-12-03T15:00:00+00:00",
    "status": "Completed",
}


@pytest.fixture
def pickup_repository(monkeypatch):
    register_mock = Mock(
        return_value=PICKUP_RESULT.copy()
    )

    monkeypatch.setattr(
        repository,
        "register_pickup",
        register_mock,
    )

    return register_mock


def authenticate(login_as, role=Rol.TRANSPORTISTA, **fields):
    user_fields = {
        "id": CARRIER_ID,
        "email": "carrier@example.com",
        "province": "Buenos Aires",
        "approved": True,
        **fields,
    }

    return login_as(role, **user_fields)


def test_authorized_carrier_can_confirm_pickup(
    client,
    login_as,
    pickup_repository,
):
    authenticate(login_as)

    response = client.post(
        ENDPOINT,
        params={"date": ROUTE_DATE.isoformat()},
    )

    assert response.status_code == 200

    result = response.json()

    assert result["laboratory_id"] == LABORATORY_ID
    assert result["status"] == "Completed"

    assert datetime.fromisoformat(
        result["picked_up_at"]
    ) == datetime.fromisoformat(
        PICKUP_RESULT["picked_up_at"]
    )

    pickup_repository.assert_called_once_with(
        carrier_id=CARRIER_ID,
        route_date=ROUTE_DATE,
        laboratory_id=LABORATORY_ID,
    )


def test_pickup_requires_authentication(
    client,
    pickup_repository,
):
    response = client.post(
        ENDPOINT,
        params={"date": ROUTE_DATE.isoformat()},
    )

    assert response.status_code == 401

    pickup_repository.assert_not_called()


@pytest.mark.parametrize(
    "role",
    [
        Rol.ADMINISTRADOR_GENERAL,
        Rol.ADMINISTRATIVO_LABORATORIO,
        Rol.BIOINFORMATICO,
        Rol.GERENTE_MEDICO,
        Rol.MEDICO_TRATANTE,
        Rol.PACIENTE,
    ],
)
def test_non_carrier_roles_cannot_confirm_pickup(
    client,
    login_as,
    pickup_repository,
    role,
):
    authenticate(login_as, role)

    response = client.post(
        ENDPOINT,
        params={"date": ROUTE_DATE.isoformat()},
    )

    assert response.status_code == 403

    pickup_repository.assert_not_called()


def test_carrier_must_change_initial_password(
    client,
    login_as,
    pickup_repository,
):
    authenticate(
        login_as,
        must_change_password=True,
    )

    response = client.post(
        ENDPOINT,
        params={"date": ROUTE_DATE.isoformat()},
    )

    assert response.status_code == 403

    pickup_repository.assert_not_called()


def test_pickup_requires_route_date(
    client,
    login_as,
    pickup_repository,
):
    authenticate(login_as)

    response = client.post(ENDPOINT)

    assert response.status_code == 422

    pickup_repository.assert_not_called()


@pytest.mark.parametrize(
    "invalid_date",
    [
        "invalid-date",
        "2026-13-03",
        "2026-02-30",
        "",
    ],
)
def test_pickup_rejects_invalid_dates(
    client,
    login_as,
    pickup_repository,
    invalid_date,
):
    authenticate(login_as)

    response = client.post(
        ENDPOINT,
        params={"date": invalid_date},
    )

    assert response.status_code == 422

    pickup_repository.assert_not_called()


@pytest.mark.parametrize(
    "laboratory_id",
    [
        "0",
        "-1",
        "invalid",
    ],
)
def test_pickup_rejects_invalid_laboratory_ids(
    client,
    login_as,
    pickup_repository,
    laboratory_id,
):
    authenticate(login_as)

    response = client.post(
        f"/logistics/daily-route/stops/{laboratory_id}/pickup",
        params={"date": ROUTE_DATE.isoformat()},
    )

    assert response.status_code == 422

    pickup_repository.assert_not_called()


@pytest.mark.parametrize(
    "status_code,error_code",
    [
        (403, "carrier_not_authorized"),
        (404, "daily_route_not_found"),
        (404, "collection_stop_not_found"),
        (409, "outdated_daily_route"),
        (409, "daily_route_already_delivered"),
        (409, "pickup_already_confirmed"),
        (409, "previous_stops_pending"),
        (409, "collection_stop_without_samples"),
        (409, "study_not_ready_for_pickup"),
        (409, "invalid_sample_appointment"),
        (409, "invalid_laboratory_province"),
        (409, "sample_already_collected_or_reassigned"),
        (409, "sample_appointment_superseded"),
        (409, "sample_superseded"),
        (409, "unresolved_resampling"),
        (409, "sample_incompatible_with_resampling"),
        (409, "concurrent_study_state_change"),
        (409, "concurrent_pickup_confirmation"),
        (500, "pickup_persistence_error"),
    ],
)
def test_pickup_preserves_business_error_response(
    client,
    login_as,
    pickup_repository,
    status_code,
    error_code,
):
    authenticate(login_as)

    pickup_repository.side_effect = BusinessRuleError(
        "Pickup operation rejected",
        status_code=status_code,
        code=error_code,
    )

    response = client.post(
        ENDPOINT,
        params={"date": ROUTE_DATE.isoformat()},
    )

    assert response.status_code == status_code

    assert response.json() == {
        "detalle": "Pickup operation rejected",
        "code": error_code,
    }

    pickup_repository.assert_called_once_with(
        carrier_id=CARRIER_ID,
        route_date=ROUTE_DATE,
        laboratory_id=LABORATORY_ID,
    )


def test_query_parameters_cannot_override_carrier_identity(
    client,
    login_as,
    pickup_repository,
):
    authenticate(login_as)

    response = client.post(
        ENDPOINT,
        params={
            "date": ROUTE_DATE.isoformat(),
            "carrier_id": OTHER_CARRIER_ID,
            "user_id": OTHER_CARRIER_ID,
        },
    )

    assert response.status_code == 200

    pickup_repository.assert_called_once_with(
        carrier_id=CARRIER_ID,
        route_date=ROUTE_DATE,
        laboratory_id=LABORATORY_ID,
    )


def test_request_body_cannot_override_pickup_parameters(
    client,
    login_as,
    pickup_repository,
):
    authenticate(login_as)

    response = client.post(
        ENDPOINT,
        params={"date": ROUTE_DATE.isoformat()},
        json={
            "carrier_id": OTHER_CARRIER_ID,
            "laboratory_id": 999,
            "date": "2026-12-04",
            "status": "Completed",
            "picked_up_at": "2026-12-04T10:00:00+00:00",
        },
    )

    assert response.status_code == 200

    pickup_repository.assert_called_once_with(
        carrier_id=CARRIER_ID,
        route_date=ROUTE_DATE,
        laboratory_id=LABORATORY_ID,
    )


def test_pickup_does_not_expose_internal_response_fields(
    client,
    login_as,
    pickup_repository,
):
    authenticate(login_as)

    pickup_repository.return_value = {
        **PICKUP_RESULT,
        "carrier_id": CARRIER_ID,
        "route_id": 80,
        "internal_details": "Private database information",
    }

    response = client.post(
        ENDPOINT,
        params={"date": ROUTE_DATE.isoformat()},
    )

    assert response.status_code == 200

    assert set(response.json()) == {
        "laboratory_id",
        "picked_up_at",
        "status",
    }


def test_invalid_repository_response_returns_safe_error(
    client,
    login_as,
    pickup_repository,
):
    authenticate(login_as)

    pickup_repository.return_value = {
        "laboratory_id": 999,
        "picked_up_at": PICKUP_RESULT["picked_up_at"],
        "status": "Completed",
    }

    response = client.post(
        ENDPOINT,
        params={"date": ROUTE_DATE.isoformat()},
    )

    assert response.status_code == 500

    assert (
        response.json()["code"]
        == "pickup_persistence_error"
    )


def test_pickup_endpoint_does_not_accept_get_requests(
    client,
    login_as,
    pickup_repository,
):
    authenticate(login_as)

    response = client.get(
        ENDPOINT,
        params={"date": ROUTE_DATE.isoformat()},
    )

    assert response.status_code == 405

    pickup_repository.assert_not_called()