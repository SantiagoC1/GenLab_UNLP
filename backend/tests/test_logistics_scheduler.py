"""Tests for the daily logistics scheduler."""

from datetime import date, datetime, time, timezone
from unittest.mock import Mock
from zoneinfo import ZoneInfo

import pytest

from app.modules.logistics import scheduler


ARGENTINA = ZoneInfo(
    "America/Argentina/Buenos_Aires"
)

ROUTE_DATE = date(2026, 12, 3)

CARRIERS = [
    {
        "id": "carrier-1",
        "province": "Buenos Aires",
    },
    {
        "id": "carrier-2",
        "province": "Córdoba",
    },
]


def local_datetime(
    day: date = ROUTE_DATE,
    hour: int = 9,
    minute: int = 0,
) -> datetime:
    return datetime.combine(
        day,
        time(hour, minute),
        tzinfo=ARGENTINA,
    )

@pytest.fixture
def dependencies(monkeypatch):
    repository = Mock()
    repository.get_active_carriers.return_value = CARRIERS
    repository.get_daily_route.return_value = None
    repository.get_pending_samples.return_value = []

    generator = Mock(return_value=10)
    optimizer = Mock()

    notification_service = Mock()
    notification_service.notify_daily_route.return_value = True

    monkeypatch.setattr(
        scheduler,
        "repository",
        repository,
    )

    monkeypatch.setattr(
        scheduler,
        "generate_daily_route",
        generator,
    )

    instance = scheduler.LogisticsScheduler(
        optimizer=optimizer,
        generation_time=time(9, 0),
        timezone="America/Argentina/Buenos_Aires",
        notification_service=notification_service,
    )

    return instance, repository, generator, optimizer

@pytest.mark.parametrize(
    "day",
    [
        date(2026, 12, 5),
        date(2026, 12, 6),
        date(2026, 12, 7),
        date(2026, 12, 8),
        date(2026, 12, 25),
    ],
)
def test_notifies_carriers_on_non_business_days(
    dependencies,
    day,
):
    instance, repository, generator, _ = dependencies

    result = instance.run(
        now=local_datetime(day),
    )

    assert result.status == "non_business_day"
    assert len(result.carriers) == 2

    assert result.generated == 0
    assert result.existing == 0
    assert result.failed == 0

    assert result.notifications_accepted == 2
    assert result.notifications_failed == 0

    repository.get_active_carriers.assert_called_once()
    repository.get_daily_route.assert_not_called()
    repository.get_pending_samples.assert_not_called()

    generator.assert_not_called()

    notifier = instance.notification_service.notify_daily_route

    assert notifier.call_count == 2

    notifier.assert_any_call(
        carrier_id="carrier-1",
        route_date=day,
    )

    notifier.assert_any_call(
        carrier_id="carrier-2",
        route_date=day,
    )


def test_skips_before_generation_time(dependencies):
    instance, repository, generator, _ = dependencies

    result = instance.run(
        now=local_datetime(hour=8, minute=59),
    )

    assert result.status == "before_generation_time"
    assert result.carriers == []

    repository.get_active_carriers.assert_not_called()
    generator.assert_not_called()


@pytest.mark.parametrize(
    "hour,minute",
    [
        (9, 0),
        (9, 1),
        (12, 30),
        (18, 0),
    ],
)
def test_generates_routes_after_scheduled_time(
    dependencies,
    hour,
    minute,
):
    instance, repository, generator, optimizer = dependencies

    generator.side_effect = [10, 11]

    result = instance.run(
        now=local_datetime(
            hour=hour,
            minute=minute,
        ),
    )

    assert result.status == "processed"
    assert result.route_date == ROUTE_DATE
    assert result.generated == 2
    assert result.existing == 0
    assert result.failed == 0

    assert [
        carrier.route_id
        for carrier in result.carriers
    ] == [10, 11]

    repository.get_active_carriers.assert_called_once()

    generator.assert_any_call(
        carrier_id="carrier-1",
        province="Buenos Aires",
        route_date=ROUTE_DATE,
        optimizer=optimizer,
    )

    generator.assert_any_call(
        carrier_id="carrier-2",
        province="Córdoba",
        route_date=ROUTE_DATE,
        optimizer=optimizer,
    )


def test_preserves_existing_routes(dependencies):
    instance, repository, generator, _ = dependencies

    repository.get_daily_route.side_effect = [
        {"id": 20},
        {"id": 21},
    ]

    result = instance.run(
        now=local_datetime(),
    )

    assert result.generated == 0
    assert result.existing == 2
    assert result.failed == 0

    assert [
        carrier.route_id
        for carrier in result.carriers
    ] == [20, 21]

    generator.assert_not_called()


def test_generates_only_missing_routes(dependencies):
    instance, repository, generator, optimizer = dependencies

    repository.get_daily_route.side_effect = [
        {"id": 20},
        None,
    ]

    result = instance.run(
        now=local_datetime(),
    )

    assert result.existing == 1
    assert result.generated == 1
    assert result.failed == 0

    generator.assert_called_once_with(
        carrier_id="carrier-2",
        province="Córdoba",
        route_date=ROUTE_DATE,
        optimizer=optimizer,
    )


def test_isolates_carrier_generation_failures(dependencies):
    instance, _, generator, _ = dependencies

    generator.side_effect = [
        RuntimeError("Integration unavailable"),
        11,
    ]

    result = instance.run(
        now=local_datetime(),
    )

    assert result.failed == 1
    assert result.generated == 1

    assert result.carriers[0].status == "failed"
    assert result.carriers[1].status == "generated"
    assert result.carriers[1].route_id == 11

    assert generator.call_count == 2


def test_isolates_carrier_repository_failures(dependencies):
    instance, repository, generator, _ = dependencies

    repository.get_daily_route.side_effect = [
        RuntimeError("Database unavailable"),
        None,
    ]

    result = instance.run(
        now=local_datetime(),
    )

    assert result.failed == 1
    assert result.generated == 1

    generator.assert_called_once()


def test_dry_run_does_not_generate_routes(dependencies):
    instance, repository, generator, _ = dependencies

    repository.get_pending_samples.side_effect = [
        [{"id": 46}],
        [],
    ]

    result = instance.run(
        now=local_datetime(),
        dry_run=True,
    )

    assert result.generated == 0
    assert result.failed == 0

    assert result.carriers[0].status == "would_generate"
    assert result.carriers[0].pending_samples == 1

    assert result.carriers[1].status == "would_generate"
    assert result.carriers[1].pending_samples == 0

    generator.assert_not_called()


def test_dry_run_preserves_existing_routes(dependencies):
    instance, repository, generator, _ = dependencies

    repository.get_daily_route.side_effect = [
        {"id": 2},
        None,
    ]

    result = instance.run(
        now=local_datetime(),
        dry_run=True,
    )

    assert result.carriers[0].status == "existing"
    assert result.carriers[0].route_id == 2

    assert result.carriers[1].status == "would_generate"

    repository.get_pending_samples.assert_called_once_with(
        "Córdoba",
        ROUTE_DATE,
    )

    generator.assert_not_called()


def test_converts_utc_to_argentina_time(dependencies):
    instance, repository, generator, _ = dependencies

    result = instance.run(
        now=datetime(
            2026,
            12,
            3,
            11,
            59,
            tzinfo=timezone.utc,
        ),
    )

    assert result.status == "before_generation_time"

    repository.get_active_carriers.assert_not_called()
    generator.assert_not_called()


def test_rejects_datetime_without_timezone(dependencies):
    instance, repository, generator, _ = dependencies

    with pytest.raises(ValueError):
        instance.run(
            now=datetime(2026, 12, 3, 9, 0),
        )

    repository.get_active_carriers.assert_not_called()
    generator.assert_not_called()


def test_handles_no_active_carriers(dependencies):
    instance, repository, generator, _ = dependencies

    repository.get_active_carriers.return_value = []

    result = instance.run(
        now=local_datetime(),
    )

    assert result.status == "processed"
    assert result.carriers == []
    assert result.generated == 0
    assert result.failed == 0

    generator.assert_not_called()


def test_handles_missing_generated_route_id(dependencies):
    instance, _, generator, _ = dependencies

    generator.return_value = None

    result = instance.run(
        now=local_datetime(),
    )

    assert result.generated == 0
    assert result.failed == 2


def test_notifies_after_route_generation(dependencies):
    instance, _, generator, _ = dependencies

    notifier = instance.notification_service.notify_daily_route

    def verify_generation(carrier_id, route_date):
        assert generator.called
        assert route_date == ROUTE_DATE
        return True

    notifier.side_effect = verify_generation

    result = instance.run(
        now=local_datetime(),
    )

    assert result.generated == 2
    assert result.notifications_accepted == 2
    assert notifier.call_count == 2


def test_notifies_existing_routes(dependencies):
    instance, repository, generator, _ = dependencies

    repository.get_daily_route.side_effect = [
        {"id": 20},
        {"id": 21},
    ]

    result = instance.run(
        now=local_datetime(),
    )

    assert result.existing == 2
    assert result.notifications_accepted == 2

    generator.assert_not_called()

    notifier = instance.notification_service.notify_daily_route

    notifier.assert_any_call(
        carrier_id="carrier-1",
        route_date=ROUTE_DATE,
    )

    notifier.assert_any_call(
        carrier_id="carrier-2",
        route_date=ROUTE_DATE,
    )


def test_does_not_notify_failed_route(dependencies):
    instance, _, generator, _ = dependencies

    generator.side_effect = [
        RuntimeError("Optimization unavailable"),
        11,
    ]

    result = instance.run(
        now=local_datetime(),
    )

    assert result.failed == 1
    assert result.generated == 1
    assert result.notifications_accepted == 1

    assert result.carriers[0].notification_status is None

    instance.notification_service.notify_daily_route.assert_called_once_with(
        carrier_id="carrier-2",
        route_date=ROUTE_DATE,
    )


def test_notification_rejection_preserves_route(dependencies):
    instance, _, _, _ = dependencies

    instance.notification_service.notify_daily_route.side_effect = [
        False,
        True,
    ]

    result = instance.run(
        now=local_datetime(),
    )

    assert result.generated == 2
    assert result.failed == 0

    assert result.notifications_failed == 1
    assert result.notifications_accepted == 1

    first_carrier = result.carriers[0]

    assert first_carrier.status == "generated"
    assert first_carrier.route_id == 10
    assert first_carrier.notification_status == "failed"
    assert first_carrier.notification_error is not None


def test_isolates_notification_exceptions(dependencies):
    instance, _, _, _ = dependencies

    instance.notification_service.notify_daily_route.side_effect = [
        RuntimeError("Notification service unavailable"),
        True,
    ]

    result = instance.run(
        now=local_datetime(),
    )

    assert result.generated == 2
    assert result.failed == 0
    assert result.notifications_failed == 1
    assert result.notifications_accepted == 1

    assert result.carriers[0].notification_error == (
        "Notification service unavailable"
    )

    assert result.carriers[1].notification_status == "accepted"


def test_retries_notification_without_regenerating_route(
    dependencies,
):
    instance, repository, generator, _ = dependencies

    notifier = instance.notification_service.notify_daily_route

    notifier.side_effect = [
        False,
        True,
        True,
        True,
    ]

    generator.side_effect = [10, 11]

    first_result = instance.run(
        now=local_datetime(),
    )

    assert first_result.generated == 2
    assert first_result.notifications_failed == 1

    repository.get_daily_route.side_effect = [
        {"id": 10},
        {"id": 11},
    ]

    second_result = instance.run(
        now=local_datetime(hour=9, minute=1),
    )

    assert second_result.generated == 0
    assert second_result.existing == 2
    assert second_result.notifications_accepted == 2
    assert second_result.notifications_failed == 0

    assert generator.call_count == 2
    assert notifier.call_count == 4


@pytest.mark.parametrize(
    "day",
    [
        ROUTE_DATE,
        date(2026, 12, 5),
        date(2026, 12, 7),
    ],
)
def test_does_not_notify_before_scheduled_time(
    dependencies,
    day,
):
    instance, repository, generator, _ = dependencies

    result = instance.run(
        now=local_datetime(
            day=day,
            hour=8,
            minute=59,
        ),
    )

    assert result.status == "before_generation_time"
    assert result.carriers == []

    repository.get_active_carriers.assert_not_called()
    generator.assert_not_called()

    instance.notification_service.notify_daily_route.assert_not_called()


def test_dry_run_skips_all_business_day_notifications(
    dependencies,
):
    instance, repository, generator, _ = dependencies

    repository.get_daily_route.side_effect = [
        {"id": 2},
        None,
    ]

    result = instance.run(
        now=local_datetime(),
        dry_run=True,
    )

    assert result.notifications_skipped == 2
    assert result.notifications_accepted == 0
    assert result.notifications_failed == 0

    assert result.carriers[0].status == "existing"
    assert result.carriers[1].status == "would_generate"

    generator.assert_not_called()

    instance.notification_service.notify_daily_route.assert_not_called()


def test_dry_run_skips_non_business_day_notifications(
    dependencies,
):
    instance, repository, generator, _ = dependencies

    result = instance.run(
        now=local_datetime(
            day=date(2026, 12, 5),
        ),
        dry_run=True,
    )

    assert result.status == "non_business_day"
    assert result.notifications_skipped == 2

    repository.get_daily_route.assert_not_called()
    repository.get_pending_samples.assert_not_called()

    generator.assert_not_called()

    instance.notification_service.notify_daily_route.assert_not_called()


def test_isolates_non_business_day_notification_failures(
    dependencies,
):
    instance, repository, generator, _ = dependencies

    instance.notification_service.notify_daily_route.side_effect = [
        RuntimeError("Notification service unavailable"),
        True,
    ]

    result = instance.run(
        now=local_datetime(
            day=date(2026, 12, 5),
        ),
    )

    assert result.status == "non_business_day"
    assert result.failed == 0
    assert result.notifications_failed == 1
    assert result.notifications_accepted == 1

    repository.get_daily_route.assert_not_called()
    generator.assert_not_called()


def test_does_not_notify_when_no_carriers_exist(dependencies):
    instance, repository, generator, _ = dependencies

    repository.get_active_carriers.return_value = []

    result = instance.run(
        now=local_datetime(),
    )

    assert result.carriers == []
    assert result.notifications_accepted == 0
    assert result.notifications_failed == 0

    generator.assert_not_called()

    instance.notification_service.notify_daily_route.assert_not_called()