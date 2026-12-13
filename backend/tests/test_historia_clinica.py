import pytest

from app.core.enums import Rol

PATIENT = {
    "id": "p-1",
    "account_user_id": "u-sesion",
    "registered_by": "m-1",
    "first_name": "Ana",
    "last_name": "Pérez",
    "dni": "30123456",
    "birth_date": "2015-03-02",
}
DOCTOR = {"id": "m-2", "first_name": "Laura", "last_name": "Gómez", "license_number": "MP-99"}


@pytest.fixture
def stored(monkeypatch):
    """Una base simulada: un paciente, un médico y los accesos dados."""
    state = {"access": set()}
    path = "app.modules.historia_clinica.repository."

    def find_patient(patient_id):
        return PATIENT if patient_id == PATIENT["id"] else None

    def find_doctor(doctor_id):
        return DOCTOR if doctor_id == DOCTOR["id"] else None

    def list_access_of_patients(patient_ids):
        return [
            {"patient_id": p, "doctor_id": d, "users": DOCTOR}
            for p, d in sorted(state["access"])
            if p in patient_ids
        ]

    monkeypatch.setattr(path + "find_patient", find_patient)
    monkeypatch.setattr(path + "find_doctor", find_doctor)
    monkeypatch.setattr(path + "list_doctors", lambda: [DOCTOR])
    monkeypatch.setattr(path + "list_patients_of_account", lambda account_id: [PATIENT])
    monkeypatch.setattr(path + "list_access_of_patients", list_access_of_patients)
    monkeypatch.setattr(path + "grant", lambda p, d: state["access"].add((p, d)))
    monkeypatch.setattr(path + "has_access", lambda p, d: (p, d) in state["access"])
    monkeypatch.setattr(
        path + "list_patients_registered_by", lambda d: [PATIENT] if d == "m-1" else []
    )
    monkeypatch.setattr(
        path + "list_patients_authorized_to",
        lambda d: [PATIENT] if ("p-1", d) in state["access"] else [],
    )
    monkeypatch.setattr(
        path + "find_clinical_summary", lambda patient_id: "Hipotonía desde el mes."
    )
    return state


def test_the_patient_lists_the_doctors_she_can_authorize(client, login_as, stored):
    login_as(Rol.PACIENTE)

    response = client.get("/historia_clinica/doctors")

    assert response.json() == [{"id": "m-2", "name": "Laura Gómez", "license_number": "MP-99"}]


def test_the_patient_authorizes_a_doctor_and_it_is_audited(client, login_as, stored, audit_entries):
    login_as(Rol.PACIENTE)

    response = client.post(
        "/historia_clinica/access", json={"patient_id": "p-1", "doctor_id": "m-2"}
    )

    assert response.status_code == 201
    assert response.json() == [
        {
            "patient_id": "p-1",
            "patient_name": "Ana Pérez",
            "doctors": [{"id": "m-2", "name": "Laura Gómez"}],
        }
    ]
    assert audit_entries == [
        {
            "entity": "historia_clinica",
            "entity_id": "p-1",
            "action": "autorizacion",
            "changed_by": "u-sesion",
            "details": {"paciente": "Ana Pérez", "medico": "Laura Gómez"},
        }
    ]


def test_the_patient_cannot_authorize_for_a_patient_of_another_account(client, login_as, stored):
    login_as(Rol.PACIENTE, id="u-otro")

    response = client.post(
        "/historia_clinica/access", json={"patient_id": "p-1", "doctor_id": "m-2"}
    )

    assert response.status_code == 404
    assert stored["access"] == set()


def test_authorizing_an_unknown_doctor_is_a_404(client, login_as, stored):
    login_as(Rol.PACIENTE)

    response = client.post("/historia_clinica/access", json={"patient_id": "p-1", "doctor_id": "x"})

    assert response.status_code == 404


def test_authorizing_without_the_data_is_a_422(client, login_as, stored):
    login_as(Rol.PACIENTE)

    assert client.post("/historia_clinica/access", json={}).status_code == 422


def test_the_doctor_who_registered_the_patient_reads_the_record_and_it_is_audited(
    client, login_as, stored, audit_entries
):
    login_as(Rol.MEDICO_TRATANTE, id="m-1")

    response = client.get("/historia_clinica/patients/p-1")

    assert response.status_code == 200
    assert response.json()["clinical_summary"] == "Hipotonía desde el mes."
    assert audit_entries[0]["action"] == "lectura"
    assert audit_entries[0]["changed_by"] == "m-1"


def test_an_authorized_doctor_reads_the_record(client, login_as, stored):
    login_as(Rol.MEDICO_TRATANTE, id="m-2")
    stored["access"].add(("p-1", "m-2"))

    assert client.get("/historia_clinica/patients/p-1").status_code == 200


def test_a_doctor_without_authorization_cannot_read_the_record(
    client, login_as, stored, audit_entries
):
    login_as(Rol.MEDICO_TRATANTE, id="m-2")

    response = client.get("/historia_clinica/patients/p-1")

    assert response.status_code == 403
    assert audit_entries == []


def test_the_patient_account_reads_the_record_without_audit(
    client, login_as, stored, audit_entries
):
    login_as(Rol.PACIENTE)

    response = client.get("/historia_clinica/patients/p-1")

    assert response.status_code == 200
    assert response.json()["clinical_summary"] == "Hipotonía desde el mes."
    assert audit_entries == []


def test_another_account_cannot_read_the_record(client, login_as, stored):
    login_as(Rol.PACIENTE, id="u-otro")

    assert client.get("/historia_clinica/patients/p-1").status_code == 403


def test_several_doctors_can_be_authorized(client, login_as, stored):
    login_as(Rol.PACIENTE)
    stored["access"].add(("p-1", "m-3"))

    response = client.post(
        "/historia_clinica/access", json={"patient_id": "p-1", "doctor_id": "m-2"}
    )

    assert len(response.json()[0]["doctors"]) == 2


def test_the_doctor_lists_his_patients_and_the_ones_that_authorized_him(client, login_as, stored):
    login_as(Rol.MEDICO_TRATANTE, id="m-2")
    assert client.get("/historia_clinica/patients").json() == []

    stored["access"].add(("p-1", "m-2"))

    assert client.get("/historia_clinica/patients").json() == [
        {"id": "p-1", "name": "Ana Pérez", "dni": "30123456"}
    ]


def test_an_unknown_patient_is_a_404(client, login_as, stored):
    login_as(Rol.MEDICO_TRATANTE, id="m-1")

    assert client.get("/historia_clinica/patients/otro").status_code == 404


@pytest.mark.parametrize("rol", [rol for rol in Rol if rol != Rol.PACIENTE])
def test_only_the_patient_manages_the_access(client, login_as, stored, rol):
    login_as(rol)

    assert client.get("/historia_clinica/access").status_code == 403
    assert client.post("/historia_clinica/access", json={}).status_code == 403


@pytest.mark.parametrize(
    "rol", [rol for rol in Rol if rol not in (Rol.MEDICO_TRATANTE, Rol.PACIENTE)]
)
def test_only_the_doctor_and_the_patient_read_the_record(client, login_as, stored, rol):
    login_as(rol)

    assert client.get("/historia_clinica/patients/p-1").status_code == 403
