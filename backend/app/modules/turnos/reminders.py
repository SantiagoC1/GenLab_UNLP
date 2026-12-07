"""Process scheduled appointment reminders using persistent notifications."""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from app.core.enums import EstadoEstudio
from app.integrations.avisos import AvisosIntegracion
from app.modules.presupuesto_pago.repositorio import RepositorioEstudios
from app.modules.turnos.reglas import ARG, ahora
from app.modules.turnos.repositorio import (
    PROGRAMADO,
    RepositorioTurnos,
    Turno,
)

logger = logging.getLogger(__name__)


@dataclass
class ReminderProcessingResult:
    selected: int = 0
    accepted: int = 0
    skipped: int = 0
    failed: int = 0


class AppointmentReminderService:
    """Process due reminders without modifying appointments or studies."""

    def __init__(
        self,
        appointments: RepositorioTurnos,
        studies: RepositorioEstudios,
        notifications: AvisosIntegracion,
        clock: Callable[[], datetime] = ahora,
    ) -> None:
        self.appointments = appointments
        self.studies = studies
        self.notifications = notifications
        self.clock = clock

    @staticmethod
    def _is_due(
        appointment: Turno,
        now: datetime,
    ) -> bool:
        return (
            appointment.estado == PROGRAMADO
            and not appointment.recordatorio.anulado
            and appointment.recordatorio.enviar_en <= now
            and appointment.inicio > now
        )

    def process_due_reminders(
        self,
        appointment_id: int | None = None,
    ) -> ReminderProcessingResult:

        result = ReminderProcessingResult()

        appointments = self.appointments.list_due_reminders(
            self.clock()
        )

        if appointment_id is not None:
            appointments = [
                appointment
                for appointment in appointments
                if appointment.id == appointment_id
            ]

        result.selected = len(appointments)

        for appointment in appointments:
            try:
                outcome = self._process_appointment(
                    appointment.id
                )

                if outcome is None:
                    result.skipped += 1
                elif outcome:
                    result.accepted += 1
                else:
                    result.failed += 1

            except Exception as error:
                result.failed += 1

                logger.error(
                    "Appointment reminder processing failed. "
                    "appointment_id=%s error_type=%s",
                    appointment.id,
                    type(error).__name__,
                )

        return result

    def _process_appointment(
        self,
        appointment_id: int,
    ) -> bool | None:

        appointment = self.appointments.obtener_turno(
            appointment_id
        )

        if appointment is None:
            return None

        if not self._is_due(appointment, self.clock()):
            return None

        study = self.studies.obtener(
            appointment.estudio_id
        )

        if study is None:
            return None

        if study.estado != EstadoEstudio.TURNO_SACADO:
            return None

        if not study.contacto_paciente:
            return None

        laboratory = self.appointments.obtener_laboratorio(
            appointment.laboratorio_id
        )

        if laboratory is None:
            return None

        # Recheck the appointment immediately before requesting
        # the notification, in case it was cancelled meanwhile.
        current = self.appointments.obtener_turno(
            appointment_id
        )

        if current is None:
            return None

        if not self._is_due(current, self.clock()):
            return None

        if (
            current.estudio_id != appointment.estudio_id
            or current.laboratorio_id != appointment.laboratorio_id
            or current.inicio != appointment.inicio
        ):
            return None

        local_start = current.inicio.astimezone(ARG)

        message = (
            "Le recordamos que tiene un turno de extracción "
            f"programado para el {local_start:%d/%m/%Y} "
            f"a las {local_start:%H:%M} en {laboratory.nombre}, "
            f"ubicado en {laboratory.direccion}. "
            "Recuerde llevar la orden de extracción "
            "y el consentimiento informado."
        )

        return self.notifications.notify_study(
            recipient=study.contacto_paciente,
            message=message,
            study_id=study.id,
            event_key=f"appointment-reminder-{current.id}",
        )