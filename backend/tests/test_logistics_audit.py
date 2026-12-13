"""La auditoría registra los cambios de un lote: entrega, retiro programado y retirado."""

from datetime import UTC, date, datetime

import pytest

from app.integrations.fedex import FedexReal
from app.modules.logistics import service

TRACKING_URL = "https://fedex.example/retiros/6f1c2b4e-8a3d-4c55-9e0a-1b2c3d4e5f60"
PICKUP_AT = datetime(2028, 5, 2, 10, 0, tzinfo=UTC)


class FakeFedex(FedexReal):
    """FedEx real sin red: devuelve el estado que se le pide."""

    def __init__(self, external_status: str = "RETIRADO"):
        self.external_status = external_status

    def programar_retiro(self, dia, hora, lugar):
        return TRACKING_URL

    def consultar_estado(self, url):
        return self.external_status


class FakeRepository:
    def __init__(self, delivery=None):
        self.delivery = delivery

    def register_delivery(self, carrier_id, route_date):
        return self.delivery

    def begin_fedex_pickup_request(self, batch_id, pickup_at):
        return {"fedex_request_started_at": "inicio"}

    def complete_fedex_pickup_request(self, batch_id, request_started_at, pickup_id, tracking_url):
        return {
            "id": batch_id,
            "state": "RetiroProgramado",
            "pickup_at": PICKUP_AT,
            "fedex_url": tracking_url,
        }

    def get_batch(self, batch_id):
        return {
            "id": batch_id,
            "state": "RetiroProgramado",
            "pickup_at": PICKUP_AT,
            "fedex_url": TRACKING_URL,
            "fedex_request_status": "confirmed",
            "fedex_pickup_id": "6f1c2b4e-8a3d-4c55-9e0a-1b2c3d4e5f60",
        }

    def confirm_fedex_collection(self, batch_id, pickup_id, changed_by):
        return {
            "id": batch_id,
            "state": "EnViajeACorea",
            "pickup_at": PICKUP_AT,
            "collected_at": PICKUP_AT,
            "fedex_url": TRACKING_URL,
        }


@pytest.fixture(autouse=True)
def valid_pickup_date(monkeypatch):
    """Evita que el test dependa del día en que se corre."""
    monkeypatch.setattr(service, "validate_fedex_pickup_date", lambda scheduled_at: PICKUP_AT)


def test_a_delivery_is_audited_for_every_batch_with_the_carrier(audit_entries):
    repository = FakeRepository(
        {
            "route_id": 5,
            "date": date(2026, 12, 9).isoformat(),
            "delivered_at": datetime(2026, 12, 9, 15, tzinfo=UTC).isoformat(),
            "study_count": 3,
            "batch_ids": [1, 2],
        }
    )

    service.register_delivery("carrier-1", date(2026, 12, 9), repository=repository)

    assert [(e["entity"], e["entity_id"], e["changed_by"]) for e in audit_entries] == [
        ("lote", "1", "carrier-1"),
        ("lote", "2", "carrier-1"),
    ]
    assert {e["details"]["cambio"] for e in audit_entries} == {"entrega_de_muestras"}


def test_scheduling_a_pickup_is_audited_with_the_user_and_the_date(audit_entries):
    service.schedule_fedex_pickup(
        3, PICKUP_AT, repository=FakeRepository(), integration=FakeFedex(), user_id="admin-1"
    )

    (entry,) = audit_entries
    assert (entry["entity"], entry["entity_id"], entry["action"]) == ("lote", "3", "modificacion")
    assert entry["changed_by"] == "admin-1"
    assert entry["details"]["cambio"] == "retiro_programado"
    assert entry["details"]["retiro"] == PICKUP_AT.isoformat()


def test_a_collected_pickup_is_audited(audit_entries):
    service.refresh_fedex_pickup(
        3, repository=FakeRepository(), integration=FakeFedex("RETIRADO"), user_id="admin-1"
    )

    (entry,) = audit_entries
    assert (entry["entity"], entry["entity_id"]) == ("lote", "3")
    assert entry["changed_by"] == "admin-1"
    assert entry["details"] == {"cambio": "retirado_por_fedex"}


def test_a_pickup_that_is_still_scheduled_is_not_audited(audit_entries):
    service.refresh_fedex_pickup(
        3, repository=FakeRepository(), integration=FakeFedex("PROGRAMADO"), user_id="admin-1"
    )

    assert audit_entries == []
