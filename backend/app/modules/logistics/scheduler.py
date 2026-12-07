"""Scheduling of daily logistics collection routes and notifications."""

import logging

from dataclasses import dataclass, field
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from app.integrations.optimizacion_recorrido import (
    OptimizacionRecorridoIntegracion,
)
from app.modules.logistics import repository
from app.modules.logistics.generation import (
    generate_daily_route,
    is_business_day,
)
from app.modules.logistics.notifications import (
    LogisticsNotificationService,
)


logger = logging.getLogger(__name__)


@dataclass
class CarrierRouteResult:
    carrier_id: str
    province: str
    status: str
    route_id: int | None = None
    pending_samples: int | None = None
    error: str | None = None
    notification_status: str | None = None
    notification_error: str | None = None


@dataclass
class ScheduleResult:
    route_date: date
    status: str
    carriers: list[CarrierRouteResult] = field(
        default_factory=list
    )

    @property
    def generated(self) -> int:
        return sum(
            result.status == "generated"
            for result in self.carriers
        )

    @property
    def existing(self) -> int:
        return sum(
            result.status == "existing"
            for result in self.carriers
        )

    @property
    def failed(self) -> int:
        return sum(
            result.status == "failed"
            for result in self.carriers
        )

    @property
    def notifications_accepted(self) -> int:
        return sum(
            result.notification_status == "accepted"
            for result in self.carriers
        )

    @property
    def notifications_failed(self) -> int:
        return sum(
            result.notification_status == "failed"
            for result in self.carriers
        )

    @property
    def notifications_skipped(self) -> int:
        return sum(
            result.notification_status == "skipped"
            for result in self.carriers
        )


class LogisticsScheduler:
    """Coordinates daily route generation and carrier notifications."""

    def __init__(
        self,
        optimizer: OptimizacionRecorridoIntegracion,
        generation_time: time,
        timezone: str,
        notification_service: LogisticsNotificationService,
    ) -> None:
        self.optimizer = optimizer
        self.generation_time = generation_time
        self.timezone = ZoneInfo(timezone)
        self.notification_service = notification_service

    def run(
        self,
        now: datetime | None = None,
        dry_run: bool = False,
    ) -> ScheduleResult:
        if now is None:
            local_now = datetime.now(self.timezone)
        else:
            if now.tzinfo is None or now.utcoffset() is None:
                raise ValueError(
                    "The current datetime must include a timezone."
                )

            local_now = now.astimezone(self.timezone)

        route_date = local_now.date()

        if local_now.time() < self.generation_time:
            return ScheduleResult(
                route_date=route_date,
                status="before_generation_time",
            )

        business_day = is_business_day(route_date)

        result = ScheduleResult(
            route_date=route_date,
            status=(
                "processed"
                if business_day
                else "non_business_day"
            ),
        )

        carriers = repository.get_active_carriers()

        for carrier in carriers:
            if business_day:
                carrier_result = self._process_carrier(
                    carrier=carrier,
                    route_date=route_date,
                    dry_run=dry_run,
                )
            else:
                carrier_result = CarrierRouteResult(
                    carrier_id=str(carrier["id"]),
                    province=carrier["province"],
                    status="non_business_day",
                )

            if carrier_result.status != "failed":
                self._process_notification(
                    carrier_result=carrier_result,
                    route_date=route_date,
                    dry_run=dry_run,
                )

            result.carriers.append(carrier_result)

        return result

    def _process_carrier(
        self,
        carrier: dict,
        route_date: date,
        dry_run: bool,
    ) -> CarrierRouteResult:
        carrier_id = str(carrier["id"])
        province = carrier["province"]

        try:
            existing_route = repository.get_daily_route(
                carrier_id,
                route_date,
            )

            if existing_route is not None:
                return CarrierRouteResult(
                    carrier_id=carrier_id,
                    province=province,
                    status="existing",
                    route_id=existing_route["id"],
                )

            if dry_run:
                samples = repository.get_pending_samples(
                    province,
                    route_date,
                )

                return CarrierRouteResult(
                    carrier_id=carrier_id,
                    province=province,
                    status="would_generate",
                    pending_samples=len(samples),
                )

            route_id = generate_daily_route(
                carrier_id=carrier_id,
                province=province,
                route_date=route_date,
                optimizer=self.optimizer,
            )

            if route_id is None:
                raise RuntimeError(
                    "Route generation returned no route ID."
                )

            return CarrierRouteResult(
                carrier_id=carrier_id,
                province=province,
                status="generated",
                route_id=route_id,
            )

        except Exception as exc:
            logger.exception(
                "Route processing failed for carrier %s",
                carrier_id,
            )

            return CarrierRouteResult(
                carrier_id=carrier_id,
                province=province,
                status="failed",
                error=str(exc),
            )

    def _process_notification(
        self,
        carrier_result: CarrierRouteResult,
        route_date: date,
        dry_run: bool,
    ) -> None:
        if dry_run:
            carrier_result.notification_status = "skipped"
            return

        try:
            accepted = (
                self.notification_service.notify_daily_route(
                    carrier_id=carrier_result.carrier_id,
                    route_date=route_date,
                )
            )

            if accepted:
                carrier_result.notification_status = "accepted"
                return

            carrier_result.notification_status = "failed"

            carrier_result.notification_error = (
                "The notification service did not accept "
                "the daily notification."
            )

            logger.warning(
                "Daily notification was not accepted for carrier %s",
                carrier_result.carrier_id,
            )

        except Exception as exc:
            carrier_result.notification_status = "failed"
            carrier_result.notification_error = str(exc)

            logger.exception(
                "Daily notification failed for carrier %s",
                carrier_result.carrier_id,
            )