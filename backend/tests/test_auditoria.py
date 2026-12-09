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

    def list_entries(entity):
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
