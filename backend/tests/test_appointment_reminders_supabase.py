"""Persistent appointment reminder tests using the fake Supabase client."""

from copy import deepcopy
from datetime import UTC, datetime, timedelta
from unittest.mock import Mock

import pytest

from app.integrations.avisos import AvisosError
from app.modules.avisos.servicio import build_study_notifications
from app.modules.presupuesto_pago.repositorio import (
    obtener_repositorio as get_studies_repository,
)
from app.modules.turnos.reglas import ARG
from app.modules.turnos.reminders import AppointmentReminderService
from app.modules.turnos.repositorio import (
    AUSENTE,
    CANCELADO,
    PROGRAMADO,
    REALIZADO,
    Recordatorio,
    obtener_repositorio as get_appointments_repository,
)
from tests.fakes import AvisosEspia
from tests.test_turnos_supabase import (
    LUCIA,
    LUCIA_ID,
    SOFIA_ID,
    db,
)


NOW = datetime(2026, 12, 2, 12, 0, tzinfo=ARG)


@pytest.fixture
def appointments(db):
    return get_appointments_repository()


@pytest.fixture
def integration():
    return AvisosEspia()


@pytest.fixture
def service_factory(db, integration):
    def create_service():
        return AppointmentReminderService(
            appointments=get_appointments_repository(),
            studies=get_studies_repository(),
            notifications=build_study_notifications(
                integration
            ),
            clock=lambda: NOW,
        )

    return create_service


@pytest.fixture
def service(service_factory):
    return service_factory()


@pytest.fixture
def due_appointment(db, appointments):
    study = next(
        study
        for study in db.rows("studies")
        if study["id"] == 1
    )

    study["state"] = "TurnoSacado"

    return create_appointment(appointments)


def create_appointment(
    repository,
    study_id=1,
    laboratory_id=1,
    starts_at=None,
    reminder_at=None,
):
    if starts_at is None:
        starts_at = NOW + timedelta(hours=12)

    if reminder_at is None:
        reminder_at = NOW - timedelta(minutes=5)

    return repository.crear_turno(
        estudio_id=study_id,
        laboratorio_id=laboratory_id,
        inicio=starts_at,
        creado_en=NOW - timedelta(days=2),
        recordatorio=Recordatorio(
            enviar_en=reminder_at,
        ),
    )


def reminder_key(appointment_id):
    return (
        f"genlab-appointment-reminder-"
        f"{appointment_id}-{LUCIA_ID}"
    )


def get_delivery(db, appointment_id):
    return next(
        delivery
        for delivery in db.rows("notification_deliveries")
        if delivery["idempotency_key"]
        == reminder_key(appointment_id)
    )


def test_reminder_persists_internal_notification(
    db,
    service,
    due_appointment,
):
    result = service.process_due_reminders()

    assert result.selected == 1
    assert result.accepted == 1
    assert result.failed == 0

    (notification,) = db.rows("notifications")

    assert notification["user_id"] == LUCIA_ID
    assert notification["study_id"] == 1
    assert notification["is_read"] is False

    assert "turno de extracción" in notification["message"]
    assert "orden de extracción" in notification["message"]
    assert "consentimiento informado" in notification["message"]


def test_reminder_persists_external_delivery(
    db,
    service,
    due_appointment,
):
    service.process_due_reminders()

    (notification,) = db.rows("notifications")

    delivery = get_delivery(
        db,
        due_appointment.id,
    )

    assert delivery["notification_id"] == notification["id"]
    assert delivery["recipient_email"] == LUCIA
    assert delivery["external_notice_id"] is not None
    assert delivery["status"] == "pendiente"


def test_repeated_processing_does_not_duplicate_records(
    db,
    service,
    integration,
    due_appointment,
):
    first = service.process_due_reminders()
    second = service.process_due_reminders()

    assert first.accepted == 1
    assert second.accepted == 1

    assert len(db.rows("notifications")) == 1
    assert len(db.rows("notification_deliveries")) == 1
    assert len(integration.para(LUCIA)) == 1


def test_recreated_service_does_not_repeat_accepted_delivery(
    db,
    service_factory,
    integration,
    due_appointment,
    monkeypatch,
):
    first_service = service_factory()

    assert first_service.process_due_reminders().accepted == 1

    original_delivery = deepcopy(
        get_delivery(db, due_appointment.id)
    )

    create_notice = Mock(
        wraps=integration.crear_aviso
    )

    monkeypatch.setattr(
        integration,
        "crear_aviso",
        create_notice,
    )

    restarted_service = service_factory()

    result = restarted_service.process_due_reminders()

    assert result.accepted == 1

    create_notice.assert_not_called()

    assert len(db.rows("notifications")) == 1
    assert len(db.rows("notification_deliveries")) == 1

    stored_delivery = get_delivery(
        db,
        due_appointment.id,
    )

    assert stored_delivery["id"] == original_delivery["id"]

    assert (
        stored_delivery["external_notice_id"]
        == original_delivery["external_notice_id"]
    )


@pytest.mark.parametrize(
    ("uncertain", "http_status", "expected_status"),
    [
        (True, 503, "incierto"),
        (False, 400, "rechazado"),
    ],
)
def test_external_failure_preserves_internal_notification(
    db,
    service,
    integration,
    due_appointment,
    monkeypatch,
    uncertain,
    http_status,
    expected_status,
):
    create_notice = Mock(
        side_effect=AvisosError(
            status_externo=http_status,
            resultado_incierto=uncertain,
        )
    )

    monkeypatch.setattr(
        integration,
        "crear_aviso",
        create_notice,
    )

    result = service.process_due_reminders()

    assert result.failed == 1
    assert result.accepted == 0

    assert len(db.rows("notifications")) == 1
    assert len(db.rows("notification_deliveries")) == 1

    delivery = get_delivery(
        db,
        due_appointment.id,
    )

    assert delivery["status"] == expected_status
    assert delivery["external_status_code"] == http_status
    assert delivery["external_notice_id"] is None


def test_uncertain_delivery_is_retried_with_same_key(
    db,
    service_factory,
    integration,
    due_appointment,
    monkeypatch,
):
    original_create_notice = integration.crear_aviso

    create_notice = Mock(
        side_effect=AvisosError(
            status_externo=503,
            resultado_incierto=True,
        )
    )

    monkeypatch.setattr(
        integration,
        "crear_aviso",
        create_notice,
    )

    first_result = (
        service_factory().process_due_reminders()
    )

    assert first_result.failed == 1

    first_arguments = deepcopy(
        create_notice.call_args.kwargs
    )

    original_delivery = deepcopy(
        get_delivery(db, due_appointment.id)
    )

    assert original_delivery["status"] == "incierto"

    recovered_create_notice = Mock(
        wraps=original_create_notice
    )

    monkeypatch.setattr(
        integration,
        "crear_aviso",
        recovered_create_notice,
    )

    second_result = (
        service_factory().process_due_reminders()
    )

    assert second_result.accepted == 1

    recovered_create_notice.assert_called_once()

    assert (
        recovered_create_notice.call_args.kwargs
        == first_arguments
    )

    delivery = get_delivery(
        db,
        due_appointment.id,
    )

    assert delivery["id"] == original_delivery["id"]
    assert delivery["status"] == "pendiente"
    assert delivery["external_notice_id"] is not None

    assert len(db.rows("notifications")) == 1
    assert len(db.rows("notification_deliveries")) == 1


def test_rejected_delivery_is_not_requested_again(
    db,
    service,
    integration,
    due_appointment,
    monkeypatch,
):
    create_notice = Mock(
        side_effect=AvisosError(
            status_externo=400,
            resultado_incierto=False,
        )
    )

    monkeypatch.setattr(
        integration,
        "crear_aviso",
        create_notice,
    )

    service.process_due_reminders()
    service.process_due_reminders()

    create_notice.assert_called_once()

    assert len(db.rows("notifications")) == 1
    assert len(db.rows("notification_deliveries")) == 1

    assert (
        get_delivery(db, due_appointment.id)["status"]
        == "rechazado"
    )


def test_blocked_patient_does_not_receive_reminder(
    db,
    service,
    integration,
    due_appointment,
):
    patient_user = next(
        user
        for user in db.rows("users")
        if user["id"] == LUCIA_ID
    )

    patient_user["blocked"] = True

    result = service.process_due_reminders()

    assert result.accepted == 0
    assert db.rows("notifications") == []
    assert db.rows("notification_deliveries") == []
    assert integration.enviados == []


def test_missing_patient_account_does_not_receive_reminder(
    db,
    service,
    integration,
    due_appointment,
):
    db.rows("users")[:] = [
        user
        for user in db.rows("users")
        if user["id"] != LUCIA_ID
    ]

    result = service.process_due_reminders()

    assert result.accepted == 0
    assert db.rows("notifications") == []
    assert db.rows("notification_deliveries") == []
    assert integration.enviados == []


def test_reminder_is_private(
    client,
    db,
    login_as,
    service,
    due_appointment,
):
    from app.core.enums import Rol

    service.process_due_reminders()

    (notification,) = db.rows("notifications")

    notification_id = notification["id"]

    login_as(
        Rol.PACIENTE,
        id=LUCIA_ID,
        email=LUCIA,
    )

    response = client.get(
        f"/avisos/{notification_id}"
    )

    assert response.status_code == 200

    login_as(
        Rol.PACIENTE,
        id=SOFIA_ID,
        email="sofia.ramirez@example.com",
    )

    response = client.get(
        f"/avisos/{notification_id}"
    )

    assert response.status_code == 404


def test_new_appointment_creates_independent_reminder(
    db,
    appointments,
    service,
    integration,
    due_appointment,
):
    assert service.process_due_reminders().accepted == 1

    appointments.marcar_turno(
        due_appointment.id,
        CANCELADO,
        anular_recordatorio=True,
    )

    new_appointment = create_appointment(
        appointments,
        study_id=due_appointment.estudio_id,
        starts_at=NOW + timedelta(hours=15),
    )

    assert service.process_due_reminders().accepted == 1

    assert len(db.rows("notifications")) == 2
    assert len(db.rows("notification_deliveries")) == 2
    assert len(integration.para(LUCIA)) == 2

    first_delivery = get_delivery(
        db,
        due_appointment.id,
    )

    second_delivery = get_delivery(
        db,
        new_appointment.id,
    )

    assert first_delivery["id"] != second_delivery["id"]

    assert (
        first_delivery["idempotency_key"]
        != second_delivery["idempotency_key"]
    )


def test_processing_preserves_appointment_study_and_history(
    db,
    service,
    due_appointment,
):
    original_appointments = deepcopy(
        db.rows("appointments")
    )

    original_studies = deepcopy(
        db.rows("studies")
    )

    original_history = deepcopy(
        db.rows("study_state_history")
    )

    assert service.process_due_reminders().accepted == 1

    assert db.rows("appointments") == original_appointments
    assert db.rows("studies") == original_studies

    assert (
        db.rows("study_state_history")
        == original_history
    )


@pytest.mark.parametrize(
    (
        "status",
        "starts_offset",
        "reminder_offset",
        "reminder_cancelled",
        "expected",
    ),
    [
        (PROGRAMADO, 60, -5, False, True),
        (PROGRAMADO, 60, 0, False, True),
        (PROGRAMADO, 60, 5, False, False),
        (PROGRAMADO, 0, -5, False, False),
        (PROGRAMADO, -60, -120, False, False),
        (PROGRAMADO, 60, -5, True, False),
        (CANCELADO, 60, -5, False, False),
        (AUSENTE, 60, -5, False, False),
        (REALIZADO, 60, -5, False, False),
        (PROGRAMADO, 60, None, False, False),
    ],
)
def test_persistent_reminder_selection(
    db,
    appointments,
    status,
    starts_offset,
    reminder_offset,
    reminder_cancelled,
    expected,
):
    starts_at = (
        NOW + timedelta(minutes=starts_offset)
    ).astimezone(UTC)

    reminder_at = (
        None
        if reminder_offset is None
        else (
            NOW + timedelta(minutes=reminder_offset)
        ).astimezone(UTC).isoformat()
    )

    db.rows("appointments").append(
        {
            "id": 100,
            "study_id": 1,
            "lab_id": 1,
            "starts_at": starts_at.isoformat(),
            "status": status,
            "created_at": (
                NOW - timedelta(days=2)
            ).astimezone(UTC).isoformat(),
            "reminder_at": reminder_at,
            "reminder_cancelled": reminder_cancelled,
        }
    )

    selected = appointments.list_due_reminders(NOW)

    assert [appointment.id for appointment in selected] == (
        [100] if expected else []
    )


def test_due_reminders_are_ordered_by_date_and_identifier(
    db,
    appointments,
):
    for appointment_id, reminder_offset in [
        (103, -5),
        (102, -10),
        (101, -10),
    ]:
        db.rows("appointments").append(
            {
                "id": appointment_id,
                "study_id": appointment_id,
                "lab_id": 1,
                "starts_at": (
                    NOW + timedelta(hours=12)
                ).astimezone(UTC).isoformat(),
                "status": PROGRAMADO,
                "created_at": (
                    NOW - timedelta(days=2)
                ).astimezone(UTC).isoformat(),
                "reminder_at": (
                    NOW + timedelta(minutes=reminder_offset)
                ).astimezone(UTC).isoformat(),
                "reminder_cancelled": False,
            }
        )

    selected = appointments.list_due_reminders(NOW)

    assert [
        appointment.id
        for appointment in selected
    ] == [101, 102, 103]


def test_due_reminder_selection_handles_multiple_pages(
    db,
    appointments,
):
    for appointment_id in range(1, 502):
        db.rows("appointments").append(
            {
                "id": appointment_id,
                "study_id": appointment_id,
                "lab_id": 1,
                "starts_at": (
                    NOW + timedelta(hours=12)
                ).astimezone(UTC).isoformat(),
                "status": PROGRAMADO,
                "created_at": (
                    NOW - timedelta(days=2)
                ).astimezone(UTC).isoformat(),
                "reminder_at": (
                    NOW - timedelta(minutes=5)
                ).astimezone(UTC).isoformat(),
                "reminder_cancelled": False,
            }
        )

    selected = appointments.list_due_reminders(NOW)

    assert len(selected) == 501

    assert [
        appointment.id
        for appointment in selected
    ] == list(range(1, 502))