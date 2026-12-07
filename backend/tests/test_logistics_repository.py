"""Tests for the persistent logistics repository."""

from datetime import date
from unittest.mock import Mock, call

from app.modules.logistics import repository


ROUTE_DATE = date(2026, 12, 3)
PROVINCE = "Buenos Aires"


def test_pending_samples_rpc_receives_province_and_date(
    monkeypatch,
):
    sample = {
        "id": 46,
        "study_id": 75,
        "appointment_id": 222,
    }

    client = Mock()
    query = client.rpc.return_value

    query.range.return_value.execute.return_value.data = [
        sample
    ]

    monkeypatch.setattr(
        repository,
        "supabase_admin",
        client,
    )

    result = repository.get_pending_samples(
        PROVINCE,
        ROUTE_DATE,
    )

    assert result == [sample]

    client.rpc.assert_called_once_with(
        "get_pending_samples",
        {
            "p_province": PROVINCE,
            "p_day": "2026-12-03",
        },
    )

    query.range.assert_called_once_with(0, 499)


def test_pending_samples_returns_empty_list(
    monkeypatch,
):
    client = Mock()

    client.rpc.return_value.range.return_value.execute.return_value.data = []

    monkeypatch.setattr(
        repository,
        "supabase_admin",
        client,
    )

    result = repository.get_pending_samples(
        PROVINCE,
        ROUTE_DATE,
    )

    assert result == []


def test_pending_samples_supports_null_response(
    monkeypatch,
):
    client = Mock()

    client.rpc.return_value.range.return_value.execute.return_value.data = None

    monkeypatch.setattr(
        repository,
        "supabase_admin",
        client,
    )

    result = repository.get_pending_samples(
        PROVINCE,
        ROUTE_DATE,
    )

    assert result == []


def test_pending_samples_retrieves_all_pages(
    monkeypatch,
):
    first_page = [
        {"id": sample_id}
        for sample_id in range(1, 501)
    ]

    second_page = [
        {"id": 501},
        {"id": 502},
    ]

    client = Mock()
    query = client.rpc.return_value

    query.range.return_value.execute.side_effect = [
        Mock(data=first_page),
        Mock(data=second_page),
    ]

    monkeypatch.setattr(
        repository,
        "supabase_admin",
        client,
    )

    result = repository.get_pending_samples(
        PROVINCE,
        ROUTE_DATE,
    )

    assert result == first_page + second_page
    assert len(result) == 502

    assert query.range.call_args_list == [
        call(0, 499),
        call(500, 999),
    ]

    assert client.rpc.call_count == 2


def test_pending_samples_handles_exact_page_size(
    monkeypatch,
):
    samples = [
        {"id": sample_id}
        for sample_id in range(1, 501)
    ]

    client = Mock()
    query = client.rpc.return_value

    query.range.return_value.execute.side_effect = [
        Mock(data=samples),
        Mock(data=[]),
    ]

    monkeypatch.setattr(
        repository,
        "supabase_admin",
        client,
    )

    result = repository.get_pending_samples(
        PROVINCE,
        ROUTE_DATE,
    )

    assert result == samples

    assert query.range.call_args_list == [
        call(0, 499),
        call(500, 999),
    ]


def test_create_daily_route_preserves_rpc_contract(
    monkeypatch,
):
    client = Mock()

    client.rpc.return_value.execute.return_value.data = 80

    monkeypatch.setattr(
        repository,
        "supabase_admin",
        client,
    )

    stops = [
        {
            "lab_id": 2,
            "sample_ids": [46],
        }
    ]

    result = repository.create_daily_route(
        carrier_id="carrier-1",
        route_date=ROUTE_DATE,
        province=PROVINCE,
        stops=stops,
    )

    assert result == 80

    client.rpc.assert_called_once_with(
        "create_daily_route",
        {
            "p_carrier_id": "carrier-1",
            "p_day": "2026-12-03",
            "p_province": PROVINCE,
            "p_stops": stops,
        },
    )


def test_active_carriers_requires_approved_unblocked_users(
    monkeypatch,
):
    client = Mock()

    query = client.table.return_value
    query.select.return_value = query
    query.eq.return_value = query
    query.not_.is_.return_value = query
    query.order.return_value = query

    carriers = [
        {
            "id": "carrier-1",
            "province": "Buenos Aires",
        },
        {
            "id": "carrier-2",
            "province": "Córdoba",
        },
    ]

    query.execute.return_value.data = carriers

    monkeypatch.setattr(
        repository,
        "supabase_admin",
        client,
    )

    result = repository.get_active_carriers()

    assert result == carriers

    client.table.assert_called_once_with("users")

    query.select.assert_called_once_with(
        "id,province"
    )

    assert query.eq.call_args_list == [
        call("role", "transportista"),
        call("approved", True),
        call("blocked", False),
    ]

    query.not_.is_.assert_called_once_with(
        "province",
        "null",
    )

    query.order.assert_called_once_with("province")


def test_active_carriers_excludes_blank_provinces(
    monkeypatch,
):
    client = Mock()

    query = client.table.return_value
    query.select.return_value = query
    query.eq.return_value = query
    query.not_.is_.return_value = query
    query.order.return_value = query

    query.execute.return_value.data = [
        {
            "id": "carrier-1",
            "province": "",
        },
        {
            "id": "carrier-2",
            "province": "   ",
        },
        {
            "id": "carrier-3",
            "province": "Buenos Aires",
        },
    ]

    monkeypatch.setattr(
        repository,
        "supabase_admin",
        client,
    )

    result = repository.get_active_carriers()

    assert result == [
        {
            "id": "carrier-3",
            "province": "Buenos Aires",
        }
    ]