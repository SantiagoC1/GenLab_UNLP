"""Tests for the daily logistics background worker."""

from datetime import date
from unittest.mock import Mock, call

import pytest

from app.modules.logistics.scheduler import (
    CarrierRouteResult,
    ScheduleResult,
)
from scripts import logistics_worker


ROUTE_DATE = date(2026, 12, 3)


def successful_result() -> ScheduleResult:
    return ScheduleResult(
        route_date=ROUTE_DATE,
        status="processed",
        carriers=[
            CarrierRouteResult(
                carrier_id="carrier-1",
                province="Buenos Aires",
                status="existing",
                route_id=2,
            ),
        ],
    )


def failed_result() -> ScheduleResult:
    return ScheduleResult(
        route_date=ROUTE_DATE,
        status="processed",
        carriers=[
            CarrierRouteResult(
                carrier_id="carrier-1",
                province="Buenos Aires",
                status="failed",
                error="Integration unavailable",
            ),
        ],
    )


def test_default_arguments():
    arguments = logistics_worker.parse_arguments([])

    assert arguments.once is False
    assert arguments.dry_run is False
    assert arguments.interval is None


def test_single_execution_argument():
    arguments = logistics_worker.parse_arguments(
        ["--once"]
    )

    assert arguments.once is True
    assert arguments.dry_run is False


def test_dry_run_argument():
    arguments = logistics_worker.parse_arguments(
        ["--once", "--dry-run"]
    )

    assert arguments.once is True
    assert arguments.dry_run is True


def test_rejects_continuous_dry_run():
    with pytest.raises(SystemExit) as error:
        logistics_worker.parse_arguments(
            ["--dry-run"]
        )

    assert error.value.code == 2


def test_accepts_custom_interval():
    arguments = logistics_worker.parse_arguments(
        ["--interval", "120"]
    )

    assert arguments.interval == 120


@pytest.mark.parametrize(
    "interval",
    ["0", "-1", "invalid"],
)
def test_rejects_invalid_interval(interval):
    with pytest.raises(SystemExit) as error:
        logistics_worker.parse_arguments(
            ["--interval", interval]
        )

    assert error.value.code == 2


def test_successful_cycle_returns_zero():
    scheduler = Mock()
    scheduler.run.return_value = successful_result()

    exit_code = logistics_worker.execute_cycle(
        scheduler
    )

    assert exit_code == 0

    scheduler.run.assert_called_once_with(
        dry_run=False
    )


def test_failed_carrier_returns_one():
    scheduler = Mock()
    scheduler.run.return_value = failed_result()

    exit_code = logistics_worker.execute_cycle(
        scheduler
    )

    assert exit_code == 1


def test_general_failure_returns_one():
    scheduler = Mock()

    scheduler.run.side_effect = RuntimeError(
        "Database unavailable"
    )

    exit_code = logistics_worker.execute_cycle(
        scheduler
    )

    assert exit_code == 1


def test_single_execution_does_not_sleep(monkeypatch):
    scheduler = Mock()
    scheduler.run.return_value = successful_result()

    sleeper = Mock()

    monkeypatch.setattr(
        logistics_worker,
        "sleep",
        sleeper,
    )

    exit_code = logistics_worker.run_worker(
        scheduler=scheduler,
        interval=60,
        once=True,
    )

    assert exit_code == 0

    scheduler.run.assert_called_once_with(
        dry_run=False
    )

    sleeper.assert_not_called()


def test_single_dry_run(monkeypatch):
    scheduler = Mock()
    scheduler.run.return_value = successful_result()

    sleeper = Mock()

    monkeypatch.setattr(
        logistics_worker,
        "sleep",
        sleeper,
    )

    exit_code = logistics_worker.run_worker(
        scheduler=scheduler,
        interval=60,
        once=True,
        dry_run=True,
    )

    assert exit_code == 0

    scheduler.run.assert_called_once_with(
        dry_run=True
    )

    sleeper.assert_not_called()


def test_retries_after_general_failure(monkeypatch):
    scheduler = Mock()

    scheduler.run.side_effect = [
        RuntimeError("Database unavailable"),
        successful_result(),
    ]

    sleeper = Mock(
        side_effect=[
            None,
            KeyboardInterrupt(),
        ]
    )

    monkeypatch.setattr(
        logistics_worker,
        "sleep",
        sleeper,
    )

    exit_code = logistics_worker.run_worker(
        scheduler=scheduler,
        interval=60,
    )

    assert exit_code == 0
    assert scheduler.run.call_count == 2

    assert sleeper.call_args_list == [
        call(60),
        call(60),
    ]


def test_retries_after_carrier_failure(monkeypatch):
    scheduler = Mock()

    scheduler.run.side_effect = [
        failed_result(),
        successful_result(),
    ]

    sleeper = Mock(
        side_effect=[
            None,
            KeyboardInterrupt(),
        ]
    )

    monkeypatch.setattr(
        logistics_worker,
        "sleep",
        sleeper,
    )

    exit_code = logistics_worker.run_worker(
        scheduler=scheduler,
        interval=30,
    )

    assert exit_code == 0
    assert scheduler.run.call_count == 2

    assert sleeper.call_args_list == [
        call(30),
        call(30),
    ]


def test_worker_rejects_invalid_interval():
    with pytest.raises(ValueError):
        logistics_worker.run_worker(
            scheduler=Mock(),
            interval=0,
        )


def test_worker_rejects_continuous_dry_run():
    with pytest.raises(ValueError):
        logistics_worker.run_worker(
            scheduler=Mock(),
            interval=60,
            dry_run=True,
        )

@pytest.fixture
def main_dependencies(monkeypatch):
    settings = Mock()

    settings.logistics_interval_seconds = 60

    settings.integracion_optimizacion_recorrido = "real"
    settings.optimizacion_recorrido_url = (
        "https://optimizer.example.test"
    )

    settings.integracion_avisos = "real"
    settings.avisos_url = (
        "https://notifications.example.test"
    )
    settings.avisos_api_key = "test-api-key"

    scheduler = Mock()
    builder = Mock(return_value=scheduler)
    runner = Mock(return_value=0)

    monkeypatch.setattr(
        logistics_worker,
        "get_settings",
        lambda: settings,
    )

    monkeypatch.setattr(
        logistics_worker,
        "build_scheduler",
        builder,
    )

    monkeypatch.setattr(
        logistics_worker,
        "run_worker",
        runner,
    )

    return settings, scheduler, builder, runner


def test_main_uses_configured_interval(main_dependencies):
    _, scheduler, _, runner = main_dependencies

    exit_code = logistics_worker.main(
        ["--once"]
    )

    assert exit_code == 0

    runner.assert_called_once_with(
        scheduler=scheduler,
        interval=60,
        once=True,
        dry_run=False,
    )


def test_main_uses_interval_override(main_dependencies):
    _, scheduler, _, runner = main_dependencies

    exit_code = logistics_worker.main(
        ["--once", "--interval", "120"]
    )

    assert exit_code == 0

    runner.assert_called_once_with(
        scheduler=scheduler,
        interval=120,
        once=True,
        dry_run=False,
    )


def test_main_rejects_simulated_integration(
    main_dependencies,
):
    settings, _, builder, runner = main_dependencies

    settings.integracion_optimizacion_recorrido = (
        "simulador"
    )

    exit_code = logistics_worker.main(
        ["--once"]
    )

    assert exit_code == 1

    builder.assert_not_called()
    runner.assert_not_called()


def test_main_rejects_missing_optimization_url(
    main_dependencies,
):
    settings, _, builder, runner = main_dependencies

    settings.optimizacion_recorrido_url = ""

    exit_code = logistics_worker.main(
        ["--once"]
    )

    assert exit_code == 1

    builder.assert_not_called()
    runner.assert_not_called()


def test_main_allows_dry_run_without_real_integration(
    main_dependencies,
):
    settings, scheduler, _, runner = main_dependencies

    settings.integracion_optimizacion_recorrido = (
        "simulador"
    )

    exit_code = logistics_worker.main(
        ["--once", "--dry-run"]
    )

    assert exit_code == 0

    runner.assert_called_once_with(
        scheduler=scheduler,
        interval=60,
        once=True,
        dry_run=True,
    )


def test_main_handles_initialization_failure(
    main_dependencies,
):
    _, _, builder, runner = main_dependencies

    builder.side_effect = RuntimeError(
        "Invalid timezone"
    )

    exit_code = logistics_worker.main(
        ["--once"]
    )

    assert exit_code == 1

    runner.assert_not_called()


def notification_failed_result() -> ScheduleResult:
    return ScheduleResult(
        route_date=ROUTE_DATE,
        status="processed",
        carriers=[
            CarrierRouteResult(
                carrier_id="carrier-1",
                province="Buenos Aires",
                status="existing",
                route_id=2,
                notification_status="failed",
                notification_error="Notification unavailable",
            ),
        ],
    )


def test_notification_failure_returns_one():
    scheduler = Mock()

    scheduler.run.return_value = notification_failed_result()

    exit_code = logistics_worker.execute_cycle(
        scheduler
    )

    assert exit_code == 1


def test_accepted_notification_returns_zero():
    scheduler = Mock()

    result = successful_result()
    result.carriers[0].notification_status = "accepted"

    scheduler.run.return_value = result

    exit_code = logistics_worker.execute_cycle(
        scheduler
    )

    assert exit_code == 0


def test_non_business_day_notification_returns_zero():
    scheduler = Mock()

    scheduler.run.return_value = ScheduleResult(
        route_date=date(2026, 12, 5),
        status="non_business_day",
        carriers=[
            CarrierRouteResult(
                carrier_id="carrier-1",
                province="Buenos Aires",
                status="non_business_day",
                notification_status="accepted",
            ),
        ],
    )

    exit_code = logistics_worker.execute_cycle(
        scheduler
    )

    assert exit_code == 0


def test_retries_after_notification_failure(monkeypatch):
    scheduler = Mock()

    scheduler.run.side_effect = [
        notification_failed_result(),
        successful_result(),
    ]

    sleeper = Mock(
        side_effect=[
            None,
            KeyboardInterrupt(),
        ]
    )

    monkeypatch.setattr(
        logistics_worker,
        "sleep",
        sleeper,
    )

    exit_code = logistics_worker.run_worker(
        scheduler=scheduler,
        interval=60,
    )

    assert exit_code == 0
    assert scheduler.run.call_count == 2

    assert sleeper.call_args_list == [
        call(60),
        call(60),
    ]


def test_main_rejects_simulated_notifications(
    main_dependencies,
):
    settings, _, builder, runner = main_dependencies

    settings.integracion_avisos = "simulador"

    exit_code = logistics_worker.main(
        ["--once"]
    )

    assert exit_code == 1

    builder.assert_not_called()
    runner.assert_not_called()


def test_main_rejects_missing_notification_url(
    main_dependencies,
):
    settings, _, builder, runner = main_dependencies

    settings.avisos_url = ""

    exit_code = logistics_worker.main(
        ["--once"]
    )

    assert exit_code == 1

    builder.assert_not_called()
    runner.assert_not_called()


def test_main_rejects_missing_notification_api_key(
    main_dependencies,
):
    settings, _, builder, runner = main_dependencies

    settings.avisos_api_key = ""

    exit_code = logistics_worker.main(
        ["--once"]
    )

    assert exit_code == 1

    builder.assert_not_called()
    runner.assert_not_called()


def test_main_allows_dry_run_without_real_notifications(
    main_dependencies,
):
    settings, scheduler, _, runner = main_dependencies

    settings.integracion_avisos = "simulador"
    settings.avisos_url = ""
    settings.avisos_api_key = ""

    exit_code = logistics_worker.main(
        ["--once", "--dry-run"]
    )

    assert exit_code == 0

    runner.assert_called_once_with(
        scheduler=scheduler,
        interval=60,
        once=True,
        dry_run=True,
    )


def test_build_scheduler_includes_notification_service(
    monkeypatch,
):
    from datetime import time

    settings = Mock()
    settings.logistics_generation_time = time(9, 0)
    settings.logistics_timezone = (
        "America/Argentina/Buenos_Aires"
    )

    optimizer = Mock()
    notification_backend = Mock()
    notification_service = Mock()

    notification_builder = Mock(
        return_value=notification_service
    )

    monkeypatch.setattr(
        logistics_worker,
        "get_settings",
        lambda: settings,
    )

    monkeypatch.setattr(
        logistics_worker,
        "obtener_optimizacion_recorrido",
        lambda: optimizer,
    )

    monkeypatch.setattr(
        logistics_worker,
        "obtener_servicio",
        lambda: notification_backend,
    )

    monkeypatch.setattr(
        logistics_worker,
        "LogisticsNotificationService",
        notification_builder,
    )

    scheduler = logistics_worker.build_scheduler()

    assert scheduler.optimizer is optimizer
    assert scheduler.notification_service is notification_service
    assert scheduler.generation_time == time(9, 0)

    notification_builder.assert_called_once_with(
        notification_backend
    )