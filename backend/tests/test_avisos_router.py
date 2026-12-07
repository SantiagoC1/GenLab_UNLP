import pytest

from app.core.enums import Rol
from app.integrations.avisos import AvisosSimulador
from app.main import app

from app.modules.avisos.repositorio import Destinatario

from app.modules.avisos.repositorio_memoria import (
    RepositorioAvisosEnMemoria,
)

from app.modules.avisos.servicio import (
    ServicioAvisos,
    obtener_servicio,
)


USER_ID = "session-user"
OTHER_USER_ID = "other-user"


@pytest.fixture
def repository():
    return RepositorioAvisosEnMemoria(
        usuarios=[
            Destinatario(
                id=USER_ID,
                email="session@example.com",
                rol=Rol.PACIENTE,
                bloqueado=False,
            ),
            Destinatario(
                id=OTHER_USER_ID,
                email="other@example.com",
                rol=Rol.PACIENTE,
                bloqueado=False,
            ),
        ],
    )


@pytest.fixture
def service(repository):
    notification_service = ServicioAvisos(
        repositorio=repository,
        integracion=AvisosSimulador(),
    )

    app.dependency_overrides[obtener_servicio] = (
        lambda: notification_service
    )

    yield notification_service

    app.dependency_overrides.pop(
        obtener_servicio,
        None,
    )


def authenticate(login_as, role=Rol.PACIENTE):
    return login_as(
        role,
        id=USER_ID,
        email="session@example.com",
    )


def test_ping_is_public(client):
    response = client.get("/avisos/ping")

    assert response.status_code == 200
    assert response.json() == {
        "modulo": "avisos",
    }


@pytest.mark.parametrize(
    "endpoint",
    [
        "/avisos",
        "/avisos/pendientes",
        "/avisos/1",
    ],
)
def test_authentication_required(
    client,
    service,
    endpoint,
):
    response = client.get(endpoint)

    assert response.status_code == 401


@pytest.mark.parametrize(
    "role",
    [
        Rol.ADMINISTRADOR_GENERAL,
        Rol.ADMINISTRATIVO_LABORATORIO,
        Rol.BIOINFORMATICO,
        Rol.GERENTE_MEDICO,
        Rol.MEDICO_TRATANTE,
        Rol.PACIENTE,
        Rol.TRANSPORTISTA,
    ],
)
def test_all_roles_can_list_notifications(
    client,
    login_as,
    service,
    role,
):
    authenticate(login_as, role)

    response = client.get("/avisos")

    assert response.status_code == 200
    assert response.json() == []


def test_list_only_own_notifications(
    client,
    login_as,
    service,
):
    authenticate(login_as)

    own = service.crear_notificacion(
        usuario_id=USER_ID,
        mensaje="Own notification",
        estudio_id=123,
    )

    service.crear_notificacion(
        usuario_id=OTHER_USER_ID,
        mensaje="Private notification",
        estudio_id=456,
    )

    response = client.get("/avisos")

    assert response.status_code == 200

    notifications = response.json()

    assert len(notifications) == 1
    assert notifications[0]["id"] == own.id
    assert notifications[0]["study_id"] == 123
    assert notifications[0]["message"] == "Own notification"
    assert notifications[0]["is_read"] is False
    assert "created_at" in notifications[0]
    assert "user_id" not in notifications[0]


def test_empty_notification_list(
    client,
    login_as,
    service,
):
    authenticate(login_as)

    response = client.get("/avisos")

    assert response.status_code == 200
    assert response.json() == []


def test_pending_notification_count(
    client,
    login_as,
    service,
):
    authenticate(login_as)

    service.crear_notificacion(
        USER_ID,
        "First notification",
    )

    service.crear_notificacion(
        USER_ID,
        "Second notification",
    )

    service.crear_notificacion(
        OTHER_USER_ID,
        "Other user's notification",
    )

    response = client.get("/avisos/pendientes")

    assert response.status_code == 200
    assert response.json() == {"count": 2}


def test_pending_count_is_zero(
    client,
    login_as,
    service,
):
    authenticate(login_as)

    response = client.get("/avisos/pendientes")

    assert response.status_code == 200
    assert response.json() == {"count": 0}


def test_get_own_notification(
    client,
    login_as,
    service,
):
    authenticate(login_as)

    notification = service.crear_notificacion(
        USER_ID,
        "Own notification",
        estudio_id=123,
    )

    response = client.get(
        f"/avisos/{notification.id}"
    )

    assert response.status_code == 200
    assert response.json()["id"] == notification.id
    assert response.json()["study_id"] == 123


def test_cannot_get_another_users_notification(
    client,
    login_as,
    service,
):
    authenticate(login_as)

    notification = service.crear_notificacion(
        OTHER_USER_ID,
        "Private notification",
    )

    response = client.get(
        f"/avisos/{notification.id}"
    )

    assert response.status_code == 404


def test_missing_notification_returns_404(
    client,
    login_as,
    service,
):
    authenticate(login_as)

    response = client.get("/avisos/999999")

    assert response.status_code == 404


def test_get_notification_does_not_mark_as_read(
    client,
    login_as,
    service,
):
    authenticate(login_as)

    notification = service.crear_notificacion(
        USER_ID,
        "Unread notification",
    )

    response = client.get(
        f"/avisos/{notification.id}"
    )

    assert response.status_code == 200
    assert response.json()["is_read"] is False

    count_response = client.get(
        "/avisos/pendientes"
    )

    assert count_response.json() == {"count": 1}


def test_notification_without_study(
    client,
    login_as,
    service,
):
    authenticate(login_as)

    notification = service.crear_notificacion(
        USER_ID,
        "General notification",
    )

    response = client.get(
        f"/avisos/{notification.id}"
    )

    assert response.status_code == 200
    assert response.json()["study_id"] is None


def test_pagination(
    client,
    login_as,
    service,
):
    authenticate(login_as)

    for number in range(5):
        service.crear_notificacion(
            USER_ID,
            f"Notification {number}",
        )

    first_response = client.get(
        "/avisos?limit=2&offset=0"
    )

    second_response = client.get(
        "/avisos?limit=2&offset=2"
    )

    assert first_response.status_code == 200
    assert second_response.status_code == 200

    first_page = first_response.json()
    second_page = second_response.json()

    assert len(first_page) == 2
    assert len(second_page) == 2

    assert {
        notification["id"]
        for notification in first_page
    }.isdisjoint({
        notification["id"]
        for notification in second_page
    })


@pytest.mark.parametrize(
    "query",
    [
        "limit=0",
        "limit=-1",
        "limit=101",
        "offset=-1",
    ],
)
def test_invalid_pagination(
    client,
    login_as,
    service,
    query,
):
    authenticate(login_as)

    response = client.get(
        f"/avisos?{query}"
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    "notification_id",
    ["0", "-1", "invalid"],
)
def test_invalid_notification_id(
    client,
    login_as,
    service,
    notification_id,
):
    authenticate(login_as)

    response = client.get(
        f"/avisos/{notification_id}"
    )

    assert response.status_code == 422


def test_query_parameter_cannot_change_owner(
    client,
    login_as,
    service,
):
    authenticate(login_as)

    service.crear_notificacion(
        USER_ID,
        "Own notification",
    )

    service.crear_notificacion(
        OTHER_USER_ID,
        "Private notification",
    )

    response = client.get(
        f"/avisos?user_id={OTHER_USER_ID}"
    )

    assert response.status_code == 200

    notifications = response.json()

    assert len(notifications) == 1
    assert notifications[0]["message"] == "Own notification"


def test_cannot_create_notifications_through_api(
    client,
    login_as,
    service,
):
    authenticate(login_as)

    response = client.post(
        "/avisos",
        json={
            "user_id": OTHER_USER_ID,
            "message": "Unauthorized notification",
        },
    )

    assert response.status_code == 405


def test_cannot_delete_notifications_through_api(
    client,
    login_as,
    service,
):
    authenticate(login_as)

    notification = service.crear_notificacion(
        USER_ID,
        "Notification",
    )

    response = client.delete(
        f"/avisos/{notification.id}"
    )

    assert response.status_code == 405