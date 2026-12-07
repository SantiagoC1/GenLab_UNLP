"""Tests for scheduled appointment reminder processing."""

from datetime import datetime, timedelta
from unittest.mock import Mock

import pytest

from app.core.enums import EstadoEstudio
from app.integrations.avisos import AvisosIntegracion
from app.modules.presupuesto_pago.repositorio import (
    EstudioParaPresupuesto,
    RepositorioEstudios,
)
from app.modules.turnos.reglas import ARG
from app.modules.turnos.reminders import AppointmentReminderService
from app.modules.turnos.repositorio import (
    AUSENTE,
    CANCELADO,
    PROGRAMADO,
    REALIZADO,
    Recordatorio,
)
from app.modules.turnos.repositorio_memoria import (
    RepositorioTurnosEnMemoria,
)


NOW = datetime(2026, 12, 2, 12, 0, tzinfo=ARG)
PATIENT_EMAIL = "patient@example.com"


@pytest.fixture
def appointments():
    return RepositorioTurnosEnMemoria()


@pytest.fixture
def studies():
    repository = Mock(spec=RepositorioEstudios)

    repository.obtener.side_effect = lambda study_id: (
        EstudioParaPresupuesto(
            id=study_id,
            paciente="Test patient",
            contacto_paciente=PATIENT_EMAIL,
            genes=[],
            estado=EstadoEstudio.TURNO_SACADO,
        )
    )

    return repository


@pytest.fixture
def notifications():
    integration = Mock(spec=AvisosIntegracion)
    integration.notify_study.return_value = True
    return integration


@pytest.fixture
def service(appointments, studies, notifications):
    return AppointmentReminderService(
        appointments=appointments,
        studies=studies,
        notifications=notifications,
        clock=lambda: NOW,
    )


def create_appointment(
    repository,
    study_id=1,
    laboratory_id=1,
    starts_at=None,
    reminder_at=None,
    status=PROGRAMADO,
    cancelled_reminder=False,
):
    if starts_at is None:
        starts_at = NOW + timedelta(hours=12)

    if reminder_at is None:
        reminder_at = NOW - timedelta(minutes=5)

    appointment = repository.crear_turno(
        estudio_id=study_id,
        laboratorio_id=laboratory_id,
        inicio=starts_at,
        creado_en=NOW - timedelta(days=2),
        recordatorio=Recordatorio(
            enviar_en=reminder_at,
            anulado=cancelled_reminder,
        ),
    )

    if status != PROGRAMADO:
        repository.marcar_turno(
            appointment.id,
            status,
        )

    return appointment


def test_due_reminder_is_processed(
    appointments,
    notifications,
    service,
):
    appointment = create_appointment(appointments)

    result = service.process_due_reminders()

    assert result.selected == 1
    assert result.accepted == 1
    assert result.skipped == 0
    assert result.failed == 0

    notifications.notify_study.assert_called_once()

    arguments = notifications.notify_study.call_args.kwargs

    assert arguments["recipient"] == PATIENT_EMAIL
    assert arguments["study_id"] == appointment.estudio_id
    assert arguments["event_key"] == (
        f"appointment-reminder-{appointment.id}"
    )


def test_reminder_contains_appointment_information(
    appointments,
    notifications,
    service,
):
    appointment = create_appointment(appointments)

    laboratory = appointments.obtener_laboratorio(
        appointment.laboratorio_id
    )

    service.process_due_reminders()

    message = (
        notifications.notify_study.call_args.kwargs["message"]
    )

    assert laboratory.nombre in message
    assert laboratory.direccion in message
    assert appointment.inicio.strftime("%d/%m/%Y") in message
    assert appointment.inicio.strftime("%H:%M") in message
    assert "orden de extracción" in message
    assert "consentimiento informado" in message


def test_future_reminder_is_not_processed(
    appointments,
    notifications,
    service,
):
    create_appointment(
        appointments,
        reminder_at=NOW + timedelta(hours=1),
    )

    result = service.process_due_reminders()

    assert result.selected == 0
    notifications.notify_study.assert_not_called()


def test_reminder_due_at_current_time_is_processed(
    appointments,
    notifications,
    service,
):
    create_appointment(
        appointments,
        reminder_at=NOW,
    )

    result = service.process_due_reminders()

    assert result.accepted == 1
    notifications.notify_study.assert_called_once()


@pytest.mark.parametrize(
    "status",
    [CANCELADO, AUSENTE, REALIZADO],
)
def test_inactive_appointments_are_not_processed(
    appointments,
    notifications,
    service,
    status,
):
    create_appointment(
        appointments,
        status=status,
    )

    result = service.process_due_reminders()

    assert result.selected == 0
    notifications.notify_study.assert_not_called()


def test_cancelled_reminder_is_not_processed(
    appointments,
    notifications,
    service,
):
    create_appointment(
        appointments,
        cancelled_reminder=True,
    )

    result = service.process_due_reminders()

    assert result.selected == 0
    notifications.notify_study.assert_not_called()


@pytest.mark.parametrize(
    "starts_at",
    [
        NOW,
        NOW - timedelta(minutes=1),
    ],
)
def test_expired_appointment_is_not_processed(
    appointments,
    notifications,
    service,
    starts_at,
):
    create_appointment(
        appointments,
        starts_at=starts_at,
    )

    result = service.process_due_reminders()

    assert result.selected == 0
    notifications.notify_study.assert_not_called()


def test_missing_study_is_skipped(
    appointments,
    studies,
    notifications,
    service,
):
    create_appointment(appointments)

    studies.obtener.side_effect = None
    studies.obtener.return_value = None

    result = service.process_due_reminders()

    assert result.selected == 1
    assert result.skipped == 1
    notifications.notify_study.assert_not_called()


@pytest.mark.parametrize(
    "state",
    [
        EstadoEstudio.CREADO,
        EstadoEstudio.PAGADO,
        EstadoEstudio.AUTORIZADO,
        EstadoEstudio.LISTO_PARA_RETIRAR,
    ],
)
def test_study_without_appointment_state_is_skipped(
    appointments,
    studies,
    notifications,
    service,
    state,
):
    create_appointment(appointments)

    studies.obtener.side_effect = None

    studies.obtener.return_value = EstudioParaPresupuesto(
        id=1,
        paciente="Test patient",
        contacto_paciente=PATIENT_EMAIL,
        genes=[],
        estado=state,
    )

    result = service.process_due_reminders()

    assert result.skipped == 1
    notifications.notify_study.assert_not_called()


def test_missing_patient_contact_is_skipped(
    appointments,
    studies,
    notifications,
    service,
):
    create_appointment(appointments)

    studies.obtener.side_effect = None

    studies.obtener.return_value = EstudioParaPresupuesto(
        id=1,
        paciente="Test patient",
        contacto_paciente="",
        genes=[],
        estado=EstadoEstudio.TURNO_SACADO,
    )

    result = service.process_due_reminders()

    assert result.skipped == 1
    notifications.notify_study.assert_not_called()


def test_missing_laboratory_is_skipped(
    appointments,
    notifications,
    service,
):
    create_appointment(
        appointments,
        laboratory_id=999999,
    )

    result = service.process_due_reminders()

    assert result.skipped == 1
    notifications.notify_study.assert_not_called()


def test_notification_failure_is_reported(
    appointments,
    notifications,
    service,
):
    create_appointment(appointments)

    notifications.notify_study.return_value = False

    result = service.process_due_reminders()

    assert result.selected == 1
    assert result.failed == 1
    assert result.accepted == 0


def test_notification_exception_is_reported(
    appointments,
    notifications,
    service,
):
    create_appointment(appointments)

    notifications.notify_study.side_effect = ConnectionError

    result = service.process_due_reminders()

    assert result.failed == 1
    assert result.accepted == 0


def test_failure_does_not_stop_other_reminders(
    appointments,
    notifications,
    service,
):
    create_appointment(
        appointments,
        study_id=1,
        laboratory_id=1,
    )

    create_appointment(
        appointments,
        study_id=2,
        laboratory_id=2,
    )

    notifications.notify_study.side_effect = [
        ConnectionError(),
        True,
    ]

    result = service.process_due_reminders()

    assert result.selected == 2
    assert result.failed == 1
    assert result.accepted == 1
    assert notifications.notify_study.call_count == 2


def test_only_requested_appointment_is_processed(
    appointments,
    notifications,
    service,
):
    create_appointment(
        appointments,
        study_id=1,
        laboratory_id=1,
    )

    selected = create_appointment(
        appointments,
        study_id=2,
        laboratory_id=2,
    )

    result = service.process_due_reminders(
        appointment_id=selected.id,
    )

    assert result.selected == 1
    assert result.accepted == 1

    arguments = notifications.notify_study.call_args.kwargs

    assert arguments["study_id"] == selected.estudio_id
    assert arguments["event_key"] == (
        f"appointment-reminder-{selected.id}"
    )


def test_unknown_appointment_id_is_not_processed(
    appointments,
    notifications,
    service,
):
    create_appointment(appointments)

    result = service.process_due_reminders(
        appointment_id=999999,
    )

    assert result.selected == 0
    notifications.notify_study.assert_not_called()


def test_repeated_processing_uses_same_idempotency_key(
    appointments,
    notifications,
    service,
):
    create_appointment(appointments)

    service.process_due_reminders()
    service.process_due_reminders()

    first_call, second_call = (
        notifications.notify_study.call_args_list
    )

    assert first_call.kwargs == second_call.kwargs


def test_new_appointment_uses_different_idempotency_key(
    appointments,
    notifications,
    service,
):
    first = create_appointment(appointments)

    service.process_due_reminders()

    appointments.marcar_turno(
        first.id,
        CANCELADO,
        anular_recordatorio=True,
    )

    second = create_appointment(
        appointments,
        study_id=first.estudio_id,
        starts_at=NOW + timedelta(hours=15),
    )

    service.process_due_reminders()

    first_call, second_call = (
        notifications.notify_study.call_args_list
    )

    assert first_call.kwargs["study_id"] == (
        second_call.kwargs["study_id"]
    )

    assert first_call.kwargs["event_key"] == (
        f"appointment-reminder-{first.id}"
    )

    assert second_call.kwargs["event_key"] == (
        f"appointment-reminder-{second.id}"
    )


def test_processing_does_not_modify_appointment_or_study(
    appointments,
    studies,
    service,
):
    appointment = create_appointment(appointments)

    service.process_due_reminders()

    stored = appointments.obtener_turno(
        appointment.id
    )

    assert stored.estado == PROGRAMADO
    assert stored.recordatorio.anulado is False

    studies.cambiar_estado.assert_not_called()


def test_appointment_cancelled_after_selection_is_skipped(
    appointments,
    notifications,
    service,
    monkeypatch,
):
    appointment = create_appointment(appointments)

    original_selection = appointments.list_due_reminders

    def select_and_cancel(now):
        selected = original_selection(now)

        appointments.marcar_turno(
            appointment.id,
            CANCELADO,
            anular_recordatorio=True,
        )

        return selected

    monkeypatch.setattr(
        appointments,
        "list_due_reminders",
        select_and_cancel,
    )

    result = service.process_due_reminders()

    assert result.selected == 1
    assert result.skipped == 1
    notifications.notify_study.assert_not_called()


def test_appointment_cancelled_before_notification_is_skipped(
    appointments,
    studies,
    notifications,
    service,
):
    appointment = create_appointment(appointments)

    def get_study_and_cancel(study_id):
        appointments.marcar_turno(
            appointment.id,
            CANCELADO,
            anular_recordatorio=True,
        )

        return EstudioParaPresupuesto(
            id=study_id,
            paciente="Test patient",
            contacto_paciente=PATIENT_EMAIL,
            genes=[],
            estado=EstadoEstudio.TURNO_SACADO,
        )

    studies.obtener.side_effect = get_study_and_cancel

    result = service.process_due_reminders()

    assert result.selected == 1
    assert result.skipped == 1
    notifications.notify_study.assert_not_called()