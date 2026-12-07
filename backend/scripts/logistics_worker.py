"""Background worker for daily logistics routes and notifications."""

import argparse
import logging

from time import sleep

from app.core.config import get_settings
from app.integrations.optimizacion_recorrido import (
    obtener_optimizacion_recorrido,
)
from app.modules.avisos.servicio import obtener_servicio
from app.modules.logistics.notifications import (
    LogisticsNotificationService,
)
from app.modules.logistics.scheduler import (
    LogisticsScheduler,
    ScheduleResult,
)


logger = logging.getLogger(__name__)


def positive_integer(value: str) -> int:
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            "The interval must be an integer."
        ) from exc

    if number <= 0:
        raise argparse.ArgumentTypeError(
            "The interval must be greater than zero."
        )

    return number


def parse_arguments(
    argv: list[str] | None = None,
) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Daily logistics route and notification worker."
    )

    parser.add_argument(
        "--once",
        action="store_true",
        help="Execute a single scheduling cycle.",
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Inspect pending routes without writes or notifications.",
    )

    parser.add_argument(
        "--interval",
        type=positive_integer,
        default=None,
        help="Override the polling interval in seconds.",
    )

    arguments = parser.parse_args(argv)

    if arguments.dry_run and not arguments.once:
        parser.error("--dry-run requires --once.")

    return arguments


def build_scheduler() -> LogisticsScheduler:
    settings = get_settings()

    notification_service = LogisticsNotificationService(
        obtener_servicio()
    )

    return LogisticsScheduler(
        optimizer=obtener_optimizacion_recorrido(),
        generation_time=settings.logistics_generation_time,
        timezone=settings.logistics_timezone,
        notification_service=notification_service,
    )


def log_result(result: ScheduleResult) -> None:
    logger.info(
        "Scheduling cycle: date=%s status=%s "
        "generated=%s existing=%s failed=%s "
        "notifications_accepted=%s "
        "notifications_failed=%s "
        "notifications_skipped=%s",
        result.route_date,
        result.status,
        result.generated,
        result.existing,
        result.failed,
        result.notifications_accepted,
        result.notifications_failed,
        result.notifications_skipped,
    )

    for carrier in result.carriers:
        logger.info(
            "Carrier result: carrier_id=%s province=%s "
            "status=%s route_id=%s pending_samples=%s "
            "notification_status=%s",
            carrier.carrier_id,
            carrier.province,
            carrier.status,
            carrier.route_id,
            carrier.pending_samples,
            carrier.notification_status,
        )


def execute_cycle(
    scheduler: LogisticsScheduler,
    dry_run: bool = False,
) -> int:
    try:
        result = scheduler.run(
            dry_run=dry_run,
        )

        log_result(result)

        return (
            1
            if result.failed or result.notifications_failed
            else 0
        )

    except Exception:
        logger.exception(
            "Logistics scheduling cycle failed."
        )

        return 1


def run_worker(
    scheduler: LogisticsScheduler,
    interval: int,
    once: bool = False,
    dry_run: bool = False,
) -> int:
    if interval <= 0:
        raise ValueError(
            "The interval must be greater than zero."
        )

    if dry_run and not once:
        raise ValueError(
            "Dry-run mode requires a single execution."
        )

    if once:
        return execute_cycle(
            scheduler,
            dry_run=dry_run,
        )

    logger.info(
        "Logistics worker started. Polling interval: %s seconds.",
        interval,
    )

    try:
        while True:
            exit_code = execute_cycle(scheduler)

            if exit_code != 0:
                logger.warning(
                    "Scheduling cycle completed with errors. "
                    "Pending operations will be retried."
                )

            sleep(interval)

    except KeyboardInterrupt:
        logger.info(
            "Logistics worker stopped."
        )

        return 0


def main(
    argv: list[str] | None = None,
) -> int:
    logging.basicConfig(
        level=logging.INFO,
        format=(
            "%(asctime)s %(levelname)s "
            "%(name)s: %(message)s"
        ),
    )

    arguments = parse_arguments(argv)
    settings = get_settings()

    interval = (
        arguments.interval
        if arguments.interval is not None
        else settings.logistics_interval_seconds
    )

    if not arguments.dry_run:
        if settings.integracion_optimizacion_recorrido != "real":
            logger.error(
                "The logistics worker requires the real "
                "route optimization integration."
            )

            return 1

        if not settings.optimizacion_recorrido_url.strip():
            logger.error(
                "The route optimization URL is missing."
            )

            return 1

        if settings.integracion_avisos != "real":
            logger.error(
                "The logistics worker requires the real "
                "notification integration."
            )

            return 1

        if not settings.avisos_url.strip():
            logger.error(
                "The notification integration URL is missing."
            )

            return 1

        if not settings.avisos_api_key.strip():
            logger.error(
                "The notification integration API key is missing."
            )

            return 1

    try:
        scheduler = build_scheduler()

    except Exception:
        logger.exception(
            "Could not initialize the logistics scheduler."
        )

        return 1

    return run_worker(
        scheduler=scheduler,
        interval=interval,
        once=arguments.once,
        dry_run=arguments.dry_run,
    )


if __name__ == "__main__":
    raise SystemExit(main())