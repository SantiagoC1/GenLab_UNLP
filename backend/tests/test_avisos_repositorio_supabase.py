from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.core.enums import Rol
from app.modules.avisos import repositorio_supabase as repository
from app.modules.avisos.repositorio import ConflictoIdempotencia

USER_ID = "11111111-1111-4111-8111-111111111111"
DELIVERY_ID = "22222222-2222-4222-8222-222222222222"
EXTERNAL_ID = "33333333-3333-4333-8333-333333333333"
TIMESTAMP = "2026-12-01T12:00:00+00:00"


@pytest.fixture
def notification_row():
    return {
        "id": 1,
        "user_id": USER_ID,
        "study_id": 123,
        "message": "Test notification",
        "is_read": False,
        "created_at": TIMESTAMP,
    }


@pytest.fixture
def delivery_row():
    return {
        "id": DELIVERY_ID,
        "notification_id": 1,
        "idempotency_key": "study-result-123",
        "external_notice_id": None,
        "recipient_email": "patient@example.com",
        "subject": "Study result",
        "status": "registrado",
        "external_status_code": None,
        "created_at": TIMESTAMP,
        "updated_at": TIMESTAMP,
        "last_checked_at": None,
    }


@pytest.fixture
def query(monkeypatch):
    query = MagicMock()

    for method in (
        "select",
        "insert",
        "upsert",
        "update",
        "eq",
        "in_",
        "order",
        "range",
        "limit",
    ):
        getattr(query, method).return_value = query

    query.execute.return_value = SimpleNamespace(
        data=[],
        count=0,
    )

    table_mock = MagicMock(return_value=query)

    monkeypatch.setattr(
        repository,
        "table",
        table_mock,
    )

    return query, table_mock


@pytest.fixture
def repo():
    return repository.RepositorioAvisosSupabase()


def test_create_notification(
    repo,
    query,
    notification_row,
):
    builder, table_mock = query

    builder.execute.return_value = SimpleNamespace(data=[notification_row])

    notification = repo.crear_notificacion(
        usuario_id=USER_ID,
        mensaje="Test notification",
        estudio_id=123,
    )

    table_mock.assert_called_once_with("notifications")

    builder.insert.assert_called_once_with(
        {
            "user_id": USER_ID,
            "study_id": 123,
            "message": "Test notification",
        }
    )

    assert notification.id == 1
    assert notification.usuario_id == USER_ID
    assert notification.estudio_id == 123
    assert notification.leida is False


def test_list_notifications_filters_by_user(
    repo,
    query,
    notification_row,
):
    builder, table_mock = query

    builder.execute.return_value = SimpleNamespace(data=[notification_row])

    notifications = repo.listar_notificaciones(
        USER_ID,
        limite=10,
        desplazamiento=20,
    )

    table_mock.assert_called_once_with("notifications")

    builder.eq.assert_called_once_with(
        "user_id",
        USER_ID,
    )

    builder.range.assert_called_once_with(20, 29)

    builder.order.assert_any_call(
        "created_at",
        desc=True,
    )

    builder.order.assert_any_call(
        "id",
        desc=True,
    )

    assert len(notifications) == 1


def test_list_empty_notifications(repo, query):
    assert repo.listar_notificaciones(USER_ID) == []


def test_get_notification_checks_ownership(
    repo,
    query,
    notification_row,
):
    builder, _ = query

    builder.execute.return_value = SimpleNamespace(data=[notification_row])

    notification = repo.obtener_notificacion(
        notificacion_id=1,
        usuario_id=USER_ID,
    )

    builder.eq.assert_any_call("id", 1)

    builder.eq.assert_any_call(
        "user_id",
        USER_ID,
    )

    assert notification.usuario_id == USER_ID


def test_missing_notification_returns_none(
    repo,
    query,
):
    assert (
        repo.obtener_notificacion(
            notificacion_id=999,
            usuario_id=USER_ID,
        )
        is None
    )


def test_count_pending_notifications(repo, query):
    builder, _ = query

    builder.execute.return_value = SimpleNamespace(
        data=[{"id": 1}],
        count=5,
    )

    result = repo.contar_pendientes(USER_ID)

    builder.select.assert_called_once_with(
        "id",
        count="exact",
    )

    builder.eq.assert_any_call(
        "user_id",
        USER_ID,
    )

    builder.eq.assert_any_call(
        "is_read",
        False,
    )

    assert result == 5


def test_register_delivery_uses_unique_key(
    repo,
    query,
    delivery_row,
):
    builder, table_mock = query

    builder.execute.side_effect = [
        SimpleNamespace(data=[]),
        SimpleNamespace(data=[delivery_row]),
    ]

    delivery = repo.registrar_envio(
        clave_idempotencia="study-result-123",
        destinatario="patient@example.com",
        asunto="Study result",
        notificacion_id=1,
    )

    table_mock.assert_any_call("notification_deliveries")

    builder.upsert.assert_called_once_with(
        {
            "idempotency_key": "study-result-123",
            "recipient_email": "patient@example.com",
            "subject": "Study result",
            "notification_id": 1,
        },
        on_conflict="idempotency_key",
        ignore_duplicates=True,
    )

    assert delivery.id == DELIVERY_ID
    assert delivery.estado == "registrado"


def test_register_delivery_detects_conflict(
    repo,
    query,
    delivery_row,
):
    builder, _ = query

    builder.execute.side_effect = [
        SimpleNamespace(data=[]),
        SimpleNamespace(data=[delivery_row]),
    ]

    with pytest.raises(ConflictoIdempotencia):
        repo.registrar_envio(
            clave_idempotencia="study-result-123",
            destinatario="other@example.com",
            asunto="Study result",
            notificacion_id=1,
        )


def test_get_delivery_by_key(
    repo,
    query,
    delivery_row,
):
    builder, _ = query

    builder.execute.return_value = SimpleNamespace(data=[delivery_row])

    delivery = repo.obtener_envio_por_clave("study-result-123")

    builder.eq.assert_called_once_with(
        "idempotency_key",
        "study-result-123",
    )

    assert delivery.id == DELIVERY_ID


def test_get_delivery_by_id(
    repo,
    query,
    delivery_row,
):
    builder, _ = query

    builder.execute.return_value = SimpleNamespace(data=[delivery_row])

    delivery = repo.obtener_envio(DELIVERY_ID)

    builder.eq.assert_called_once_with(
        "id",
        DELIVERY_ID,
    )

    assert delivery.id == DELIVERY_ID


def test_update_delivery(
    repo,
    query,
    delivery_row,
):
    builder, _ = query

    updated_row = {
        **delivery_row,
        "status": "pendiente",
        "external_notice_id": EXTERNAL_ID,
    }

    builder.execute.return_value = SimpleNamespace(data=[updated_row])

    delivery = repo.actualizar_envio(
        envio_id=DELIVERY_ID,
        estado="pendiente",
        aviso_externo_id=EXTERNAL_ID,
    )

    builder.update.assert_called_once_with(
        {
            "status": "pendiente",
            "external_status_code": None,
            "external_notice_id": EXTERNAL_ID,
        }
    )

    builder.eq.assert_called_once_with(
        "id",
        DELIVERY_ID,
    )

    assert delivery.estado == "pendiente"
    assert delivery.aviso_externo_id == EXTERNAL_ID


def test_update_missing_delivery(repo, query):
    with pytest.raises(LookupError):
        repo.actualizar_envio(
            envio_id=DELIVERY_ID,
            estado="incierto",
        )


def test_list_pending_deliveries(
    repo,
    query,
    delivery_row,
):
    builder, _ = query

    builder.execute.return_value = SimpleNamespace(data=[delivery_row])

    deliveries = repo.listar_envios_pendientes(limite=25)

    builder.in_.assert_called_once_with(
        "status",
        ["registrado", "incierto", "pendiente"],
    )

    builder.limit.assert_called_once_with(25)

    assert len(deliveries) == 1


def test_get_user_by_email(repo, query):
    builder, table_mock = query

    builder.execute.return_value = SimpleNamespace(
        data=[
            {
                "id": USER_ID,
                "email": "patient@example.com",
                "role": "paciente",
                "blocked": False,
            }
        ]
    )

    user = repo.obtener_usuario_por_email(" PATIENT@example.com ")

    table_mock.assert_called_once_with("users")

    builder.eq.assert_called_once_with(
        "email",
        "patient@example.com",
    )

    assert user.id == USER_ID
    assert user.rol == Rol.PACIENTE


def test_get_user_by_id(repo, query):
    builder, _ = query

    builder.execute.return_value = SimpleNamespace(
        data=[
            {
                "id": USER_ID,
                "email": "patient@example.com",
                "role": "paciente",
                "blocked": False,
            }
        ]
    )

    user = repo.obtener_usuario(USER_ID)

    builder.eq.assert_called_once_with(
        "id",
        USER_ID,
    )

    assert user.id == USER_ID


def test_list_users_by_role_excludes_blocked(
    repo,
    query,
):
    builder, _ = query

    builder.execute.return_value = SimpleNamespace(
        data=[
            {
                "id": USER_ID,
                "email": "admin@example.com",
                "role": "administrativo_laboratorio",
                "blocked": False,
            }
        ]
    )

    users = repo.listar_usuarios_por_rol(Rol.ADMINISTRATIVO_LABORATORIO)

    builder.eq.assert_any_call(
        "role",
        "administrativo_laboratorio",
    )

    builder.eq.assert_any_call(
        "blocked",
        False,
    )

    assert len(users) == 1


@pytest.mark.parametrize(
    "limit, offset",
    [
        (0, 0),
        (-1, 0),
        (10, -1),
    ],
)
def test_invalid_notification_pagination(
    repo,
    query,
    limit,
    offset,
):
    with pytest.raises(ValueError):
        repo.listar_notificaciones(
            USER_ID,
            limite=limit,
            desplazamiento=offset,
        )


def test_invalid_delivery_limit(repo, query):
    with pytest.raises(ValueError):
        repo.listar_envios_pendientes(limite=0)


def test_repository_factory_returns_supabase(
    monkeypatch,
):
    from app.core import dev_auth
    from app.modules.avisos.repositorio import (
        obtener_repositorio,
    )

    monkeypatch.setattr(
        dev_auth,
        "is_enabled",
        lambda: True,
    )

    assert isinstance(
        obtener_repositorio(),
        repository.RepositorioAvisosSupabase,
    )
