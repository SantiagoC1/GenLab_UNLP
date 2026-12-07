from copy import deepcopy

import pytest

from app.core.enums import Rol

URL = "/consulta_medica/studies/7/history"

STUDY = {"id": 7, "requested_by": "u-sesion", "patients": {"account_user_id": "otra-cuenta"}}

HISTORY = [
    {
        "id": 1,
        "from_state": None,
        "to_state": "Creado",
        "changed_at": "2026-12-01T10:00:00+00:00",
        "users": {"first_name": "Ana", "last_name": "Gómez"},
    },
    {
        "id": 2,
        "from_state": "Creado",
        "to_state": "Pagado",
        "changed_at": "2026-12-02T11:30:00+00:00",
        "users": None,
    },
]


@pytest.fixture
def stored(monkeypatch):
    """Reemplaza las consultas de Supabase y devuelve el estudio de prueba."""
    study = deepcopy(STUDY)
    monkeypatch.setattr(
        "app.modules.consulta_medica.repository.find_study_with_owners",
        lambda study_id: study if study_id == 7 else None,
    )
    monkeypatch.setattr(
        "app.modules.consulta_medica.repository.list_state_history", lambda study_id: HISTORY
    )
    return study


def test_the_doctor_who_requested_the_study_sees_its_history(client, login_as, stored):
    login_as(Rol.MEDICO_TRATANTE)

    response = client.get(URL)

    assert response.status_code == 200
    assert response.json() == [
        {
            "id": 1,
            "from_state": None,
            "to_state": "Creado",
            "changed_at": "2026-12-01T10:00:00+00:00",
            "changed_by_name": "Ana Gómez",
            "seconds_since_previous": None,
        },
        {
            "id": 2,
            "from_state": "Creado",
            "to_state": "Pagado",
            "changed_at": "2026-12-02T11:30:00+00:00",
            "changed_by_name": None,
            "seconds_since_previous": 91800,
        },
    ]


def test_another_doctor_does_not_see_it(client, login_as, stored):
    login_as(Rol.MEDICO_TRATANTE, id="otro-medico")

    assert client.get(URL).status_code == 404


def test_the_patient_sees_the_history_of_his_account_study(client, login_as, stored):
    login_as(Rol.PACIENTE)
    stored["patients"]["account_user_id"] = "u-sesion"

    assert client.get(URL).status_code == 200


def test_a_patient_does_not_see_the_study_of_another_account(client, login_as, stored):
    login_as(Rol.PACIENTE)

    assert client.get(URL).status_code == 404


def test_the_laboratory_administrative_sees_any_study(client, login_as, stored):
    login_as(Rol.ADMINISTRATIVO_LABORATORIO)

    assert client.get(URL).status_code == 200


def test_a_study_that_does_not_exist_is_a_404(client, login_as, stored):
    login_as(Rol.ADMINISTRATIVO_LABORATORIO)

    assert client.get("/consulta_medica/studies/99/history").status_code == 404


@pytest.mark.parametrize(
    "rol",
    [
        rol
        for rol in Rol
        if rol not in (Rol.MEDICO_TRATANTE, Rol.PACIENTE, Rol.ADMINISTRATIVO_LABORATORIO)
    ],
)
def test_the_other_roles_cannot_see_the_history(client, login_as, stored, rol):
    login_as(rol)

    assert client.get(URL).status_code == 403


CHANGES = [
    {"study_id": 1, "from_state": None, "to_state": "Creado", "changed_at": "2026-12-01T10:00:00Z"},
    {
        "study_id": 1,
        "from_state": "Creado",
        "to_state": "Pagado",
        "changed_at": "2026-12-01T12:00:00Z",
    },
    {"study_id": 2, "from_state": None, "to_state": "Creado", "changed_at": "2026-12-01T09:00:00Z"},
    {
        "study_id": 2,
        "from_state": "Creado",
        "to_state": "Pagado",
        "changed_at": "2026-12-01T13:00:00Z",
    },
]


def test_the_average_time_between_states_compares_changes_of_the_same_study(
    client, login_as, monkeypatch
):
    login_as(Rol.GERENTE_MEDICO)
    monkeypatch.setattr(
        "app.modules.consulta_medica.repository.list_all_state_changes", lambda: CHANGES
    )

    response = client.get("/consulta_medica/state-times")

    assert response.status_code == 200
    assert response.json() == [
        {"from_state": "Creado", "to_state": "Pagado", "average_seconds": 10800, "studies": 2}
    ]


@pytest.mark.parametrize(
    "rol",
    [rol for rol in Rol if rol not in (Rol.ADMINISTRATIVO_LABORATORIO, Rol.GERENTE_MEDICO)],
)
def test_the_other_roles_cannot_see_the_average_times(client, login_as, rol):
    login_as(rol)

    assert client.get("/consulta_medica/state-times").status_code == 403
