import pytest

from app.core.enums import Rol

URL = "/auditoria"

ROW = {
    "id": 3,
    "entity": "paciente",
    "entity_id": "p-1",
    "action": "alta",
    "changed_at": "2026-12-01T10:00:00+00:00",
    "details": {"nombre": "Ana Pérez"},
    "users": {"first_name": "Mario", "last_name": "López"},
}


@pytest.fixture
def stored(monkeypatch):
    """Reemplaza la consulta de Supabase y guarda con qué filtro se pidió."""
    asked = []

    def list_entries(entity, entity_id=None):
        asked.append(entity)
        return [ROW]

    monkeypatch.setattr("app.modules.auditoria.repository.list_entries", list_entries)
    return asked


def test_the_general_administrator_sees_the_entries_with_the_name_of_the_user(
    client, login_as, stored
):
    login_as(Rol.ADMINISTRADOR_GENERAL)

    response = client.get(URL)

    assert response.status_code == 200
    assert stored == [None]
    assert response.json() == [
        {
            "id": 3,
            "entity": "paciente",
            "entity_id": "p-1",
            "action": "alta",
            "changed_at": "2026-12-01T10:00:00+00:00",
            "changed_by_name": "Mario López",
            "details": {"nombre": "Ana Pérez"},
        }
    ]


def test_it_filters_by_entity(client, login_as, stored):
    login_as(Rol.ADMINISTRADOR_GENERAL)

    client.get(URL, params={"entity": "familiares"})

    assert stored == ["familiares"]


def test_an_unknown_entity_is_a_422(client, login_as, stored):
    login_as(Rol.ADMINISTRADOR_GENERAL)

    assert client.get(URL, params={"entity": "otra"}).status_code == 422


@pytest.mark.parametrize("rol", [rol for rol in Rol if rol != Rol.ADMINISTRADOR_GENERAL])
def test_only_the_general_administrator_sees_the_audit(client, login_as, stored, rol):
    login_as(rol)

    assert client.get(URL).status_code == 403


def test_it_filters_by_the_id_of_the_entity(client, login_as, monkeypatch):
    login_as(Rol.ADMINISTRADOR_GENERAL)
    asked = []

    def list_entries(entity, entity_id=None):
        asked.append((entity, entity_id))
        return []

    monkeypatch.setattr("app.modules.auditoria.repository.list_entries", list_entries)

    assert client.get(URL, params={"entity": "estudio", "entity_id": "7"}).status_code == 200
    client.get(URL)

    assert asked == [("estudio", "7"), (None, None)]


@pytest.mark.parametrize("entity", ["estudio", "lote"])
def test_the_study_and_the_batch_are_valid_entities(client, login_as, stored, entity):
    login_as(Rol.ADMINISTRADOR_GENERAL)

    assert client.get(URL, params={"entity": entity}).status_code == 200


def test_record_audit_safely_swallows_a_failure_and_keeps_the_entry_when_it_works(
    monkeypatch, audit_entries
):
    from app.modules.auditoria.service import record_audit_safely

    record_audit_safely("estudio", "1", "alta", "u-1", {"cambio": "pago"})
    assert audit_entries == [
        {
            "entity": "estudio",
            "entity_id": "1",
            "action": "alta",
            "changed_by": "u-1",
            "details": {"cambio": "pago"},
        }
    ]

    def broken(row):
        raise RuntimeError("down")

    monkeypatch.setattr("app.modules.auditoria.repository.insert", broken)
    record_audit_safely("estudio", "1", "alta", None)
