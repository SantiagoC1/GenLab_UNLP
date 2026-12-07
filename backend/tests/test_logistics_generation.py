"""Tests for daily collection route generation."""

from datetime import date
from unittest.mock import Mock

import pytest

from app.core.errors import InvalidIntegration
from app.modules.logistics import generation


def make_sample(
    sample_id,
    lab_id,
    latitude,
    longitude,
):
    return {
        "id": sample_id,
        "appointments": {
            "extraction_labs": {
                "id": lab_id,
                "address": f"Laboratory {lab_id}",
                "latitude": latitude,
                "longitude": longitude,
            }
        },
    }


def make_laboratory(
    lab_id,
    latitude,
    longitude,
):
    return {
        "lab_id": lab_id,
        "address": f"Laboratory {lab_id}",
        "latitude": latitude,
        "longitude": longitude,
        "sample_ids": [lab_id * 10],
    }


def make_laboratories():
    return [
        make_laboratory(1, -34.60, -58.38),
        make_laboratory(2, -34.92, -57.95),
        make_laboratory(3, -34.56, -58.45),
        make_laboratory(4, -34.75, -58.40),
    ]


def test_samples_are_grouped_by_laboratory():
    samples = [
        make_sample(100, 1, -34.60, -58.38),
        make_sample(101, 1, -34.60, -58.38),
        make_sample(102, 2, -34.92, -57.95),
    ]

    laboratories = generation.group_samples_by_lab(
        samples
    )

    assert len(laboratories) == 2

    assert laboratories[0]["lab_id"] == 1
    assert laboratories[0]["sample_ids"] == [100, 101]
    assert laboratories[0]["latitude"] == -34.60
    assert laboratories[0]["longitude"] == -58.38

    assert laboratories[1]["lab_id"] == 2
    assert laboratories[1]["sample_ids"] == [102]


@pytest.mark.parametrize("count", [0, 1, 2])
def test_small_routes_do_not_call_ma9(count):
    laboratories = make_laboratories()[:count]

    optimizer = Mock()

    stops = generation.order_stops(
        laboratories,
        optimizer,
    )

    optimizer.ordenar_recorrido.assert_not_called()

    assert [
        stop["lab_id"]
        for stop in stops
    ] == [
        laboratory["lab_id"]
        for laboratory in laboratories
    ]


def test_ma9_receives_coordinates_and_orders_stops():
    laboratories = make_laboratories()

    optimizer = Mock()

    optimizer.ordenar_recorrido.side_effect = (
        lambda points: [
            points[0],
            points[2],
            points[1],
            points[3],
        ]
    )

    stops = generation.order_stops(
        laboratories,
        optimizer,
    )

    optimizer.ordenar_recorrido.assert_called_once_with(
        [
            {"lat": -34.60, "lon": -58.38},
            {"lat": -34.92, "lon": -57.95},
            {"lat": -34.56, "lon": -58.45},
            {"lat": -34.75, "lon": -58.40},
        ]
    )

    assert stops == [
        {"lab_id": 1, "sample_ids": [10]},
        {"lab_id": 3, "sample_ids": [30]},
        {"lab_id": 2, "sample_ids": [20]},
        {"lab_id": 4, "sample_ids": [40]},
    ]


def test_duplicate_coordinates_preserve_all_laboratories():
    laboratories = make_laboratories()

    laboratories[2]["latitude"] = (
        laboratories[1]["latitude"]
    )

    laboratories[2]["longitude"] = (
        laboratories[1]["longitude"]
    )

    optimizer = Mock()

    optimizer.ordenar_recorrido.side_effect = (
        lambda points: points
    )

    stops = generation.order_stops(
        laboratories,
        optimizer,
    )

    assert [
        stop["lab_id"]
        for stop in stops
    ] == [1, 2, 3, 4]

    assert [
        stop["sample_ids"]
        for stop in stops
    ] == [[10], [20], [30], [40]]


@pytest.mark.parametrize(
    "latitude, longitude",
    [
        (None, -58.38),
        (-34.60, None),
        (91, -58.38),
        (-34.60, 181),
        (float("nan"), -58.38),
        (-34.60, float("inf")),
        (0, 0),
    ],
)
def test_invalid_coordinates_are_rejected(
    latitude,
    longitude,
):
    laboratory = make_laboratory(
        1,
        latitude,
        longitude,
    )

    optimizer = Mock()

    with pytest.raises(ValueError):
        generation.order_stops(
            [laboratory],
            optimizer,
        )

    optimizer.ordenar_recorrido.assert_not_called()


@pytest.mark.parametrize(
    "order",
    [
        [0, 1, 2],
        [0, 1, 1, 3],
        [1, 0, 2, 3],
        [0, 1, 3, 2],
    ],
)
def test_invalid_optimizer_responses_are_rejected(
    order,
):
    optimizer = Mock()

    optimizer.ordenar_recorrido.side_effect = (
        lambda points: [
            points[index]
            for index in order
        ]
    )

    with pytest.raises(InvalidIntegration):
        generation.order_stops(
            make_laboratories(),
            optimizer,
        )


def test_existing_route_is_not_regenerated(
    monkeypatch,
):
    get_daily_route = Mock(
        return_value={"id": 50}
    )

    get_pending_samples = Mock()
    create_daily_route = Mock()

    monkeypatch.setattr(
        generation.repository,
        "get_daily_route",
        get_daily_route,
    )

    monkeypatch.setattr(
        generation.repository,
        "get_pending_samples",
        get_pending_samples,
    )

    monkeypatch.setattr(
        generation.repository,
        "create_daily_route",
        create_daily_route,
    )

    optimizer = Mock()

    result = generation.generate_daily_route(
        carrier_id="carrier-1",
        province="Buenos Aires",
        route_date=date(2026, 12, 3),
        optimizer=optimizer,
    )

    assert result == 50

    get_pending_samples.assert_not_called()
    create_daily_route.assert_not_called()

    optimizer.ordenar_recorrido.assert_not_called()


def test_weekend_does_not_generate_routes(
    monkeypatch,
):
    get_daily_route = Mock()

    monkeypatch.setattr(
        generation.repository,
        "get_daily_route",
        get_daily_route,
    )

    optimizer = Mock()

    result = generation.generate_daily_route(
        carrier_id="carrier-1",
        province="Buenos Aires",
        route_date=date(2026, 12, 5),
        optimizer=optimizer,
    )

    assert result is None

    get_daily_route.assert_not_called()
    optimizer.ordenar_recorrido.assert_not_called()


def test_generated_route_is_persisted_in_optimized_order(
    monkeypatch,
):
    samples = [
        make_sample(100, 1, -34.60, -58.38),
        make_sample(101, 2, -34.92, -57.95),
        make_sample(102, 3, -34.56, -58.45),
        make_sample(103, 4, -34.75, -58.40),
    ]

    monkeypatch.setattr(
        generation.repository,
        "get_daily_route",
        Mock(return_value=None),
    )

    monkeypatch.setattr(
        generation.repository,
        "get_pending_samples",
        Mock(return_value=samples),
    )

    create_daily_route = Mock(return_value=80)

    monkeypatch.setattr(
        generation.repository,
        "create_daily_route",
        create_daily_route,
    )

    optimizer = Mock()

    optimizer.ordenar_recorrido.side_effect = (
        lambda points: [
            points[0],
            points[2],
            points[1],
            points[3],
        ]
    )

    result = generation.generate_daily_route(
        carrier_id="carrier-1",
        province="Buenos Aires",
        route_date=date(2026, 12, 3),
        optimizer=optimizer,
    )

    assert result == 80

    create_daily_route.assert_called_once_with(
        carrier_id="carrier-1",
        route_date=date(2026, 12, 3),
        province="Buenos Aires",
        stops=[
            {"lab_id": 1, "sample_ids": [100]},
            {"lab_id": 3, "sample_ids": [102]},
            {"lab_id": 2, "sample_ids": [101]},
            {"lab_id": 4, "sample_ids": [103]},
        ],
    )


def test_optimizer_failure_does_not_persist_route(
    monkeypatch,
):
    samples = [
        make_sample(100, 1, -34.60, -58.38),
        make_sample(101, 2, -34.92, -57.95),
        make_sample(102, 3, -34.56, -58.45),
    ]

    monkeypatch.setattr(
        generation.repository,
        "get_daily_route",
        Mock(return_value=None),
    )

    monkeypatch.setattr(
        generation.repository,
        "get_pending_samples",
        Mock(return_value=samples),
    )

    create_daily_route = Mock()

    monkeypatch.setattr(
        generation.repository,
        "create_daily_route",
        create_daily_route,
    )

    optimizer = Mock()

    optimizer.ordenar_recorrido.side_effect = (
        InvalidIntegration("optimizacion_recorrido")
    )

    with pytest.raises(InvalidIntegration):
        generation.generate_daily_route(
            carrier_id="carrier-1",
            province="Buenos Aires",
            route_date=date(2026, 12, 3),
            optimizer=optimizer,
        )

    create_daily_route.assert_not_called()


def test_generation_queries_samples_for_the_route_date(
    monkeypatch,
):
    route_date = date(2026, 12, 3)

    monkeypatch.setattr(
        generation.repository,
        "get_daily_route",
        Mock(return_value=None),
    )

    get_pending_samples = Mock(
        return_value=[
            make_sample(
                46,
                2,
                -34.92145,
                -57.95453,
            )
        ]
    )

    monkeypatch.setattr(
        generation.repository,
        "get_pending_samples",
        get_pending_samples,
    )

    create_daily_route = Mock(return_value=80)

    monkeypatch.setattr(
        generation.repository,
        "create_daily_route",
        create_daily_route,
    )

    optimizer = Mock()

    result = generation.generate_daily_route(
        carrier_id="carrier-1",
        province="Buenos Aires",
        route_date=route_date,
        optimizer=optimizer,
    )

    assert result == 80

    get_pending_samples.assert_called_once_with(
        "Buenos Aires",
        route_date,
    )

    create_daily_route.assert_called_once_with(
        carrier_id="carrier-1",
        route_date=route_date,
        province="Buenos Aires",
        stops=[
            {
                "lab_id": 2,
                "sample_ids": [46],
            }
        ],
    )

    optimizer.ordenar_recorrido.assert_not_called()


def test_generation_persists_empty_route_without_ma9(
    monkeypatch,
):
    route_date = date(2026, 12, 3)

    monkeypatch.setattr(
        generation.repository,
        "get_daily_route",
        Mock(return_value=None),
    )

    monkeypatch.setattr(
        generation.repository,
        "get_pending_samples",
        Mock(return_value=[]),
    )

    create_daily_route = Mock(return_value=81)

    monkeypatch.setattr(
        generation.repository,
        "create_daily_route",
        create_daily_route,
    )

    optimizer = Mock()

    result = generation.generate_daily_route(
        carrier_id="carrier-1",
        province="Buenos Aires",
        route_date=route_date,
        optimizer=optimizer,
    )

    assert result == 81

    create_daily_route.assert_called_once_with(
        carrier_id="carrier-1",
        route_date=route_date,
        province="Buenos Aires",
        stops=[],
    )

    optimizer.ordenar_recorrido.assert_not_called()


def test_sample_query_failure_does_not_create_route(
    monkeypatch,
):
    monkeypatch.setattr(
        generation.repository,
        "get_daily_route",
        Mock(return_value=None),
    )

    monkeypatch.setattr(
        generation.repository,
        "get_pending_samples",
        Mock(
            side_effect=RuntimeError(
                "Database unavailable"
            )
        ),
    )

    create_daily_route = Mock()

    monkeypatch.setattr(
        generation.repository,
        "create_daily_route",
        create_daily_route,
    )

    optimizer = Mock()

    with pytest.raises(
        RuntimeError,
        match="Database unavailable",
    ):
        generation.generate_daily_route(
            carrier_id="carrier-1",
            province="Buenos Aires",
            route_date=date(2026, 12, 3),
            optimizer=optimizer,
        )

    create_daily_route.assert_not_called()
    optimizer.ordenar_recorrido.assert_not_called()