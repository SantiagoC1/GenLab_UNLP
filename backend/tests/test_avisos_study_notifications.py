from unittest.mock import Mock

import pytest

from app.core.enums import Rol
from app.integrations.avisos import (
    AvisosError,
    AvisosIntegracion,
    AvisosSimulador,
)
from app.modules.avisos.repositorio import Destinatario
from app.modules.avisos.repositorio_memoria import (
    RepositorioAvisosEnMemoria,
)
from app.modules.avisos.servicio import (
    PersistentStudyNotifications,
    ServicioAvisos,
)

EMAIL = "patient@example.com"
USER_ID = "patient-1"
STUDY_ID = 44
MESSAGE = "El presupuesto de tu estudio está disponible."
EVENT_KEY = "budget-44"


@pytest.fixture
def repository():
    return RepositorioAvisosEnMemoria(
        usuarios=[
            Destinatario(
                id=USER_ID,
                email=EMAIL,
                rol=Rol.PACIENTE,
                bloqueado=False,
            ),
            Destinatario(
                id="patient-2",
                email="other@example.com",
                rol=Rol.PACIENTE,
                bloqueado=False,
            ),
            Destinatario(
                id="blocked-patient",
                email="blocked@example.com",
                rol=Rol.PACIENTE,
                bloqueado=True,
            ),
        ]
    )


@pytest.fixture
def integration():
    return AvisosSimulador()


@pytest.fixture
def service(repository, integration):
    return ServicioAvisos(repository, integration)


def notify(service, **changes):
    arguments = {
        "recipient": EMAIL,
        "message": MESSAGE,
        "study_id": STUDY_ID,
        "event_key": EVENT_KEY,
    }
    arguments.update(changes)
    return service.notify_study(**arguments)


def test_creates_internal_notification(service, repository):
    assert notify(service) is True

    notifications = repository.listar_notificaciones(USER_ID)

    assert len(notifications) == 1
    assert notifications[0].estudio_id == STUDY_ID
    assert notifications[0].mensaje == MESSAGE
    assert notifications[0].leida is False


def test_notification_is_private(service, repository):
    notify(service)

    assert repository.contar_pendientes(USER_ID) == 1
    assert repository.listar_notificaciones("patient-2") == []


def test_registers_external_delivery(service, repository):
    notify(service)

    delivery = repository.obtener_envio_por_clave(f"genlab-{EVENT_KEY}-{USER_ID}")

    assert delivery is not None
    assert delivery.estado == "pendiente"
    assert delivery.aviso_externo_id is not None
    assert delivery.destinatario == EMAIL

    notification = repository.listar_notificaciones(USER_ID)[0]

    assert delivery.notificacion_id == notification.id


def test_repeated_event_does_not_duplicate_notification(
    service,
    repository,
    integration,
    monkeypatch,
):
    create_notice = Mock(wraps=integration.crear_aviso)

    monkeypatch.setattr(
        integration,
        "crear_aviso",
        create_notice,
    )

    assert notify(service) is True
    assert notify(service) is True

    assert len(repository.listar_notificaciones(USER_ID)) == 1
    assert len(repository.envios) == 1
    assert create_notice.call_count == 1


def test_different_events_create_separate_notifications(
    service,
    repository,
):
    notify(service)

    notify(
        service,
        event_key="payment-44",
        message="El pago fue registrado.",
    )

    assert len(repository.listar_notificaciones(USER_ID)) == 2
    assert len(repository.envios) == 2


def test_same_event_with_different_message_is_rejected(
    service,
    repository,
):
    notify(service)

    with pytest.raises(ValueError):
        notify(service, message="Different message.")

    assert len(repository.listar_notificaciones(USER_ID)) == 1


def test_same_event_with_different_study_is_rejected(
    service,
    repository,
):
    notify(service)

    with pytest.raises(ValueError):
        notify(service, study_id=45)

    assert len(repository.listar_notificaciones(USER_ID)) == 1


def test_unknown_recipient_is_rejected(service, repository):
    with pytest.raises(LookupError):
        notify(service, recipient="unknown@example.com")

    assert repository.envios == {}
    assert repository.listar_notificaciones(USER_ID) == []


def test_blocked_recipient_is_not_notified(
    service,
    repository,
):
    assert (
        notify(
            service,
            recipient="blocked@example.com",
        )
        is False
    )

    assert repository.envios == {}
    assert repository.listar_notificaciones("blocked-patient") == []


@pytest.mark.parametrize("study_id", [0, -1])
def test_invalid_study_identifier_is_rejected(
    service,
    repository,
    study_id,
):
    with pytest.raises(ValueError):
        notify(service, study_id=study_id)

    assert repository.envios == {}


def test_empty_message_is_rejected(service, repository):
    with pytest.raises(ValueError):
        notify(service, message="   ")

    assert repository.envios == {}
    assert repository.listar_notificaciones(USER_ID) == []


@pytest.mark.parametrize(
    ("uncertain", "expected_status"),
    [
        (False, "rechazado"),
        (True, "incierto"),
    ],
)
def test_external_failure_preserves_internal_notification(
    service,
    repository,
    integration,
    monkeypatch,
    uncertain,
    expected_status,
):
    create_notice = Mock(
        side_effect=AvisosError(
            status_externo=500 if uncertain else 400,
            resultado_incierto=uncertain,
        )
    )

    monkeypatch.setattr(
        integration,
        "crear_aviso",
        create_notice,
    )

    assert notify(service) is False

    assert repository.contar_pendientes(USER_ID) == 1

    delivery = repository.obtener_envio_por_clave(f"genlab-{EVENT_KEY}-{USER_ID}")

    assert delivery.estado == expected_status


def test_persistent_adapter_delegates_to_service():
    service = Mock()
    service.notify_study.return_value = True

    adapter = PersistentStudyNotifications(service)

    assert notify(adapter) is True

    service.notify_study.assert_called_once_with(
        recipient=EMAIL,
        message=MESSAGE,
        study_id=STUDY_ID,
        event_key=EVENT_KEY,
    )


def test_persistent_adapter_preserves_legacy_operation():
    service = Mock()
    service.integracion.enviar_aviso.return_value = True

    adapter = PersistentStudyNotifications(service)

    assert (
        adapter.enviar_aviso(
            EMAIL,
            "email",
            MESSAGE,
        )
        is True
    )

    service.integracion.enviar_aviso.assert_called_once_with(
        EMAIL,
        "email",
        MESSAGE,
    )


class LegacyAdapter(AvisosIntegracion):
    def __init__(self):
        self.send = Mock(return_value=True)

    def enviar_aviso(
        self,
        destinatario,
        canal,
        mensaje,
    ):
        return self.send(destinatario, canal, mensaje)


def test_legacy_adapter_remains_compatible():
    adapter = LegacyAdapter()

    assert notify(adapter) is True

    adapter.send.assert_called_once_with(
        EMAIL,
        "email",
        MESSAGE,
    )


def test_legacy_adapter_preserves_failure():
    adapter = LegacyAdapter()
    adapter.send.return_value = False

    assert notify(adapter) is False


def test_legacy_adapter_preserves_exception():
    adapter = LegacyAdapter()
    adapter.send.side_effect = ConnectionError("Service unavailable.")

    with pytest.raises(ConnectionError):
        notify(adapter)
