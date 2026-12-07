"""Run the persistent appointment reminder worker."""

import argparse
import logging
import time

from app.core.config import get_settings
from app.integrations.avisos import obtener_avisos
from app.modules.avisos.servicio import build_study_notifications
from app.modules.presupuesto_pago.repositorio import (
    obtener_repositorio as get_studies_repository,
)
from app.modules.turnos.reglas import ahora
from app.modules.turnos.reminders import AppointmentReminderService
from app.modules.turnos.repositorio import (
    obtener_repositorio as get_appointments_repository,
)

logger = logging.getLogger(__name__)

DEFAULT_INTERVAL_SECONDS = 60


def positive_integer(value: str) -> int:
    number = int(value)

    if number <= 0:
        raise argparse.ArgumentTypeError(
            "The value must be greater than zero."
        )

    return number


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Process scheduled appointment reminders."
    )

    parser.add_argument(
        "--once",
        action="store_true",
        help="Process reminders once and exit.",
    )

    parser.add_argument(
        "--appointment-id",
        type=positive_integer,
        help="Process only the specified appointment.",
    )

    parser.add_argument(
        "--interval",
        type=positive_integer,
        default=DEFAULT_INTERVAL_SECONDS,
        help="Seconds between processing cycles.",
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="List eligible appointments without sending notifications.",
    )

    arguments = parser.parse_args()

    if arguments.appointment_id is not None and not arguments.once:
        parser.error("--appointment-id requires --once.")

    if arguments.dry_run and not arguments.once:
        parser.error("--dry-run requires --once.")

    return arguments


def build_service() -> AppointmentReminderService:
    return AppointmentReminderService(
        appointments=get_appointments_repository(),
        studies=get_studies_repository(),
        notifications=build_study_notifications(
            obtener_avisos()
        ),
    )


def run_dry_run(
    appointment_id: int | None,
) -> None:

    repository = get_appointments_repository()

    appointments = repository.list_due_reminders(
        ahora()
    )

    if appointment_id is not None:
        appointments = [
            appointment
            for appointment in appointments
            if appointment.id == appointment_id
        ]

    logger.info(
        "Dry run completed. eligible_appointments=%s",
        len(appointments),
    )

    for appointment in appointments:
        logger.info(
            "Eligible appointment. "
            "appointment_id=%s study_id=%s "
            "starts_at=%s reminder_at=%s",
            appointment.id,
            appointment.estudio_id,
            appointment.inicio.isoformat(),
            appointment.recordatorio.enviar_en.isoformat(),
        )


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    arguments = parse_arguments()

    if arguments.dry_run:
        run_dry_run(arguments.appointment_id)
        return 0

    settings = get_settings()

    if settings.integracion_avisos != "real":
        logger.error(
            "The reminder worker requires the real "
            "notification integration."
        )
        return 1

    if not settings.avisos_url or not settings.avisos_api_key:
        logger.error(
            "The notification integration is not configured."
        )
        return 1

    service = build_service()

    logger.info(
        "Appointment reminder worker started. "
        "interval_seconds=%s run_once=%s",
        arguments.interval,
        arguments.once,
    )

    try:
        while True:
            try:
                result = service.process_due_reminders(
                    appointment_id=arguments.appointment_id
                )

                logger.info(
                    "Reminder processing completed. "
                    "selected=%s accepted=%s skipped=%s failed=%s",
                    result.selected,
                    result.accepted,
                    result.skipped,
                    result.failed,
                )

                if arguments.once:
                    return 1 if result.failed else 0

            except Exception as error:
                logger.error(
                    "Reminder processing cycle failed. "
                    "error_type=%s",
                    type(error).__name__,
                )

                if arguments.once:
                    return 1

            time.sleep(arguments.interval)

    except KeyboardInterrupt:
        logger.info("Appointment reminder worker stopped.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())