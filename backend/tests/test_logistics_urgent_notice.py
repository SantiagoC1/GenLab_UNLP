"""Aviso a los administrativos cuando un lote se cierra por Pompe urgente (escenario 30, ep. 5)."""

from datetime import UTC, date, datetime

from app.integrations.avisos import AvisosIntegracion
from app.modules.logistics.service import notify_urgent_batches, register_delivery


class FakeAvisos(AvisosIntegracion):
    def __init__(self, fail: bool = False):
        self.fail = fail
        self.calls: list[dict] = []

    def enviar_aviso(self, destinatario, canal, mensaje):
        return True

    def notify_role(self, role, message, study_id, event_key=None):
        if self.fail:
            raise RuntimeError("avisos caído")
        self.calls.append(
            {"role": role, "message": message, "study_id": study_id, "event_key": event_key}
        )
        return True


class FakeRepository:
    def __init__(self, batches, studies, delivery=None):
        self.batches = batches
        self.studies = studies
        self.delivery = delivery

    def get_batch(self, batch_id):
        return self.batches.get(batch_id)

    def get_batch_studies(self, batch_id):
        return self.studies.get(batch_id, [])

    def register_delivery(self, carrier_id, route_date):
        return self.delivery


def _repo():
    return FakeRepository(
        batches={1: {"closure_reason": "pompe_urgent"}, 2: {"closure_reason": "capacity"}},
        studies={
            1: [
                {"id": 10, "batch_id": 1, "state": "EnLaboratorioCentral", "pompe_urgent": False},
                {"id": 11, "batch_id": 1, "state": "EnLaboratorioCentral", "pompe_urgent": True},
            ],
            2: [{"id": 20, "batch_id": 2, "state": "EnLaboratorioCentral", "pompe_urgent": False}],
        },
    )


def test_notifies_the_administrators_of_an_urgent_batch_with_an_idempotent_key():
    avisos = FakeAvisos()

    notify_urgent_batches([1, 2], _repo(), avisos)

    assert len(avisos.calls) == 1
    call = avisos.calls[0]
    assert call["role"] == "administrativo_laboratorio"
    assert call["study_id"] == 11
    assert call["event_key"] == "urgent-batch-closed-1"
    assert "#1" in call["message"]


def test_does_not_notify_for_a_batch_closed_by_capacity():
    avisos = FakeAvisos()

    notify_urgent_batches([2], _repo(), avisos)

    assert avisos.calls == []


def test_a_notification_failure_does_not_break_the_delivery():
    notify_urgent_batches([1], _repo(), FakeAvisos(fail=True))


def test_register_delivery_notifies_after_saving():
    repo = _repo()
    repo.delivery = {
        "route_id": 5,
        "date": date(2026, 12, 9).isoformat(),
        "delivered_at": datetime(2026, 12, 9, 15, tzinfo=UTC).isoformat(),
        "study_count": 3,
        "batch_ids": [1, 2],
    }
    avisos = FakeAvisos()

    delivery = register_delivery("carrier", date(2026, 12, 9), repository=repo, avisos=avisos)

    assert delivery.batch_ids == [1, 2]
    assert [c["event_key"] for c in avisos.calls] == ["urgent-batch-closed-1"]
