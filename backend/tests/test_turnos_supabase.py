"""Booking, cancelling and sampling end to end on the database repositories (the fake client).

No repository is overridden: studies, appointments, samples, resamplings and the history of the
states go through the real wiring, with the fake Supabase client under all of them.
"""

from datetime import UTC, date, datetime

import pytest

from app.core.enums import Rol
from app.core.errors import BusinessRuleError
from app.integrations.avisos import obtener_avisos
from app.main import app
from app.modules.consulta_medica import service as study_service
from app.modules.turnos import reglas
from app.modules.turnos import remuestreos as modulo_remuestreos
from app.modules.turnos.reglas import ARG
from app.modules.turnos.servicio import TurnosServicio
from tests.fake_supabase import FakeSupabase
from tests.fakes import AvisosEspia

LUCIA = "lucia.fernandez@example.com"
SOFIA = "sofia.ramirez@example.com"
LUCIA_ID, SOFIA_ID, ADMIN_ID = "u-lucia", "u-sofia", "u-admin"
AHORA = datetime(2026, 11, 2, 10, 7, tzinfo=ARG)
HOY = date(2026, 11, 2)
MARTES = date(2026, 11, 3)


def a_las(hora: int, minuto: int = 0, dia: date = MARTES) -> datetime:
    return datetime(dia.year, dia.month, dia.day, hora, minuto, tzinfo=ARG)


def paciente(patient_id: str, account: str, nombre: str, dni: str) -> dict:
    return {
        "id": patient_id,
        "account_user_id": account,
        "first_name": nombre,
        "last_name": "Prueba",
        "dni": dni,
    }


@pytest.fixture
def db(monkeypatch):
    """Lucía's study (1) and Sofía's (2) are Pagado, and Sofía's second one (3) is Creado."""
    fake = FakeSupabase(
        users=[
            {"id": ADMIN_ID, "email": "admin@example.com", "role": Rol.ADMINISTRATIVO_LABORATORIO},
            {"id": "u-doctor", "email": "ana.perez@example.com", "role": Rol.MEDICO_TRATANTE},
            {"id": LUCIA_ID, "email": LUCIA, "role": Rol.PACIENTE},
            {"id": SOFIA_ID, "email": SOFIA, "role": Rol.PACIENTE},
        ],
        patients=[
            paciente("p-lucia", LUCIA_ID, "Lucía", "30111222"),
            paciente("p-sofia", SOFIA_ID, "Sofía", "30333444"),
        ],
        studies=[
            {"id": 1, "patient_id": "p-lucia", "requested_by": "u-doctor", "state": "Pagado"},
            {"id": 2, "patient_id": "p-sofia", "requested_by": "u-doctor", "state": "Pagado"},
            {"id": 3, "patient_id": "p-sofia", "requested_by": "u-doctor", "state": "Creado"},
        ],
        study_state_history=[
            {"study_id": 1, "from_state": "Creado", "to_state": "Pagado", "changed_by": None},
            {"study_id": 2, "from_state": "Creado", "to_state": "Pagado", "changed_by": None},
        ],
        extraction_labs=[
            {
                "id": n,
                "name": f"Laboratorio de extracción {n}",
                "address": f"Calle {n}",
                "province": "Córdoba",
                "latitude": -31.42,
                "longitude": -64.18,
            }
            for n in (1, 2)
        ],
    )
    monkeypatch.setattr("app.core.dev_auth.is_enabled", lambda: False)
    monkeypatch.setattr("app.core.supabase_tables.supabase_admin", fake)
    monkeypatch.setattr("app.modules.consulta_medica.repository.supabase_admin", fake)
    monkeypatch.setattr("app.database.supabase_admin", fake)
    monkeypatch.setattr(modulo_remuestreos, "_supabase", None)
    app.dependency_overrides.pop(modulo_remuestreos.obtener_repositorio, None)
    return fake


@pytest.fixture
def avisos():
    espia = AvisosEspia()
    app.dependency_overrides[obtener_avisos] = lambda: espia
    return espia


@pytest.fixture(autouse=True)
def reloj():
    app.dependency_overrides[reglas.ahora] = lambda: AHORA


def como_lucia(login_as):
    login_as(Rol.PACIENTE, id=LUCIA_ID, email=LUCIA)


def como_sofia(login_as):
    login_as(Rol.PACIENTE, id=SOFIA_ID, email=SOFIA)


def como_administrativo(login_as):
    login_as(Rol.ADMINISTRATIVO_LABORATORIO, id=ADMIN_ID, email="admin@example.com")


def reservar(client, inicio, estudio=1, laboratorio=1):
    return client.post(
        "/turnos/reservas",
        json={"estudio_id": estudio, "laboratorio_id": laboratorio, "inicio": inicio.isoformat()},
    )


def estado(db, estudio: int) -> str:
    return next(s["state"] for s in db.rows("studies") if s["id"] == estudio)


def historial(db, estudio: int) -> list[tuple]:
    return [
        (h["from_state"], h["to_state"], h["changed_by"])
        for h in db.rows("study_state_history")
        if h["study_id"] == estudio
    ]


def programados(db) -> list[dict]:
    return [a for a in db.rows("appointments") if a["status"] == "Programado"]


# --- the map and the free slots -----------------------------------------------------------


def test_the_labs_come_from_the_table_with_their_next_free_appointment(client, db, login_as):
    como_lucia(login_as)

    labs = client.get("/turnos/laboratorios").json()

    assert [lab["id"] for lab in labs] == [1, 2]
    assert labs[0]["nombre"] == "Laboratorio de extracción 1"
    assert labs[0]["proximo_turno"] == a_las(10, 15, HOY).isoformat()


def test_the_next_free_appointment_skips_what_is_taken_in_one_query(client, db, login_as):
    como_lucia(login_as)
    # today is fully taken in the lab 1
    for inicio in reglas.turnos_del_dia(HOY):
        db.rows("appointments").append(
            {
                "id": 100 + len(db.rows("appointments")),
                "study_id": 99,
                "lab_id": 1,
                "starts_at": inicio.astimezone(UTC).isoformat(),
                "status": "Programado",
                "created_at": AHORA.isoformat(),
                "reminder_at": None,
                "reminder_cancelled": False,
            }
        )
    consultas = lambda: len([s for s in db.selects if s[0] == "appointments"])  # noqa: E731
    antes = consultas()

    labs = client.get("/turnos/laboratorios").json()

    assert labs[0]["proximo_turno"] == a_las(9, 0).isoformat()  # tomorrow
    assert labs[1]["proximo_turno"] == a_las(10, 15, HOY).isoformat()
    assert consultas() - antes == 1


def test_a_booked_slot_is_no_longer_offered(client, db, login_as, avisos):
    como_lucia(login_as)
    assert reservar(client, a_las(9)).status_code == 201

    libres = client.get(
        "/turnos/laboratorios/1/turnos-libres", params={"fecha": MARTES.isoformat()}
    ).json()["turnos"]

    assert a_las(9).isoformat() not in libres
    assert len(libres) == 35


# --- booking ------------------------------------------------------------------------------


def test_booking_saves_the_appointment_and_moves_the_study_with_its_history(
    client, db, login_as, avisos
):
    como_lucia(login_as)

    r = reservar(client, a_las(9, 30))

    assert r.status_code == 201
    cuerpo = r.json()
    assert (cuerpo["estado"], cuerpo["estudio_id"], cuerpo["laboratorio"]["id"]) == (
        "Programado",
        1,
        1,
    )
    assert datetime.fromisoformat(cuerpo["inicio"]) == a_las(9, 30)
    (fila,) = db.rows("appointments")
    assert (fila["study_id"], fila["lab_id"], fila["status"]) == (1, 1, "Programado")
    assert estado(db, 1) == "TurnoSacado"
    # the state change went through change_study_state: one history row, with who did it
    assert historial(db, 1)[-1] == ("Pagado", "TurnoSacado", LUCIA_ID)
    assert "03/11/2026 a las 09:30" in avisos.para(LUCIA)[0]
    assert [t["id"] for t in client.get("/turnos/mis-turnos").json()] == [fila["id"]]


def test_a_slot_taken_by_someone_else_is_reported_and_leaves_the_study_able_to_book(
    client, db, login_as, avisos
):
    como_lucia(login_as)
    assert reservar(client, a_las(9)).status_code == 201
    como_sofia(login_as)

    r = reservar(client, a_las(9), estudio=2)

    assert r.status_code == 409
    assert r.json()["code"] == "turno_ocupado"
    assert "turno de extracción se ocupó" in r.json()["detalle"]
    assert estado(db, 2) == "Pagado"
    assert historial(db, 2) == [("Creado", "Pagado", None)]
    assert len(programados(db)) == 1
    # she can take another one right away
    assert reservar(client, a_las(9, 15), estudio=2).status_code == 201


def test_two_patients_taking_the_same_slot_together_leave_one_booking_and_no_server_error(
    client, db, login_as, avisos, monkeypatch
):
    """Sofía reads her study, Lucía books the slot, and only then Sofía tries to book it."""
    original = TurnosServicio.estudio_del_paciente
    entro_lucia = []

    def con_lucia_en_el_medio(self, contacto, estudio_id):
        estudio = original(self, contacto, estudio_id)
        if contacto == SOFIA and not entro_lucia:
            entro_lucia.append(True)
            como_lucia(login_as)
            assert reservar(client, a_las(11)).status_code == 201  # the other request wins
            como_sofia(login_as)
        return estudio

    monkeypatch.setattr(TurnosServicio, "estudio_del_paciente", con_lucia_en_el_medio)
    como_sofia(login_as)

    r = reservar(client, a_las(11), estudio=2)

    assert r.status_code == 409
    assert r.json()["code"] == "turno_ocupado"
    (ganado,) = programados(db)
    assert ganado["study_id"] == 1
    assert estado(db, 1) == "TurnoSacado"
    assert estado(db, 2) == "Pagado"
    assert historial(db, 2) == [("Creado", "Pagado", None)]
    assert avisos.para(SOFIA) == []


def test_the_same_study_booking_twice_together_is_one_appointment(
    client, db, login_as, avisos, monkeypatch
):
    """The index of one active appointment per study also answers with a clear error."""
    como_lucia(login_as)
    original = TurnosServicio.estudio_del_paciente
    reservado = []

    def con_otra_reserva_en_el_medio(self, contacto, estudio_id):
        estudio = original(self, contacto, estudio_id)
        if not reservado:
            reservado.append(True)
            assert reservar(client, a_las(9)).status_code == 201
        return estudio

    monkeypatch.setattr(TurnosServicio, "estudio_del_paciente", con_otra_reserva_en_el_medio)

    r = reservar(client, a_las(9, 15))

    assert r.status_code == 409
    assert r.json()["code"] == "ya_tiene_turno"
    assert len(programados(db)) == 1


def test_if_the_study_cannot_change_state_the_slot_goes_back_to_the_book(
    client, db, login_as, avisos, monkeypatch
):
    como_lucia(login_as)
    original = study_service.change_study_state

    def concurrente(*args, **kwargs):
        raise BusinessRuleError("El estudio cambió de estado mientras se procesaba el pedido.")

    monkeypatch.setattr(study_service, "change_study_state", concurrente)

    r = reservar(client, a_las(9))

    assert r.status_code == 409
    assert programados(db) == []
    assert db.rows("appointments")[0]["status"] == "Cancelado"
    assert estado(db, 1) == "Pagado"
    # the slot is free for the next one
    monkeypatch.setattr(study_service, "change_study_state", original)
    como_sofia(login_as)
    assert reservar(client, a_las(9), estudio=2).status_code == 201


def test_a_creado_study_cannot_book_and_nothing_is_written(client, db, login_as, avisos):
    como_sofia(login_as)

    r = reservar(client, a_las(9), estudio=3)

    assert r.status_code == 409
    assert r.json()["code"] == "estudio_no_habilitado"
    assert db.rows("appointments") == []


def test_an_unknown_lab_or_someone_elses_study_is_not_found(client, db, login_as, avisos):
    como_lucia(login_as)
    assert reservar(client, a_las(9), laboratorio=999).status_code == 404
    assert reservar(client, a_las(9), estudio=2).status_code == 404
    assert db.rows("appointments") == []


# --- cancelling ---------------------------------------------------------------------------


def test_cancelling_frees_the_slot_returns_the_study_and_writes_the_history(
    client, db, login_as, avisos
):
    como_lucia(login_as)
    turno = reservar(client, a_las(9)).json()["id"]

    r = client.post(f"/turnos/{turno}/cancelar")

    assert r.status_code == 200
    assert r.json()["turno"]["estado"] == "Cancelado"
    assert r.json()["turno"]["recordatorio_para"] is None
    assert r.json()["estudio_estado"] == "Pagado"
    fila = db.rows("appointments")[0]
    assert (fila["status"], fila["reminder_cancelled"]) == ("Cancelado", True)
    assert estado(db, 1) == "Pagado"
    assert historial(db, 1)[-2:] == [
        ("Pagado", "TurnoSacado", LUCIA_ID),
        ("TurnoSacado", "Pagado", LUCIA_ID),
    ]
    assert "Canceló su turno" in avisos.para(LUCIA)[-1]
    # the slot is free: someone else takes it and the first patient can book again
    como_sofia(login_as)
    assert reservar(client, a_las(9), estudio=2).status_code == 201
    como_lucia(login_as)
    assert reservar(client, a_las(9, 15)).status_code == 201


def test_a_cancelled_appointment_cannot_be_cancelled_again(client, db, login_as, avisos):
    como_lucia(login_as)
    turno = reservar(client, a_las(9)).json()["id"]
    client.post(f"/turnos/{turno}/cancelar")

    r = client.post(f"/turnos/{turno}/cancelar")

    assert r.status_code == 409
    assert r.json()["code"] == "turno_no_vigente"
    assert len(historial(db, 1)) == 3


def test_nobody_cancels_the_appointment_of_someone_else(client, db, login_as, avisos):
    como_lucia(login_as)
    turno = reservar(client, a_las(9)).json()["id"]
    como_sofia(login_as)

    assert client.post(f"/turnos/{turno}/cancelar").status_code == 404
    assert programados(db)[0]["id"] == turno


# --- absences -----------------------------------------------------------------------------


def test_an_absence_is_counted_and_the_study_can_book_again(client, db, login_as, avisos):
    como_lucia(login_as)
    turno = reservar(client, a_las(9)).json()["id"]
    app.dependency_overrides[reglas.ahora] = lambda: a_las(10)
    como_administrativo(login_as)

    r = client.post(f"/turnos/{turno}/inasistencia")

    assert r.status_code == 200
    assert (r.json()["inasistencias"], r.json()["estudio_estado"]) == (1, "TurnoSacado")
    assert db.rows("appointments")[0]["status"] == "Ausente"
    assert client.get("/turnos/agenda").json() == []
    como_lucia(login_as)
    (habilitado,) = client.get("/turnos/habilitados").json()
    assert (habilitado["motivo"], habilitado["inasistencias"]) == ("nueva_reserva", 1)
    app.dependency_overrides[reglas.ahora] = lambda: AHORA
    assert reservar(client, a_las(9, 15, date(2026, 11, 4))).status_code == 201


# --- samples ------------------------------------------------------------------------------


def test_the_sample_is_registered_and_the_study_moves_on_with_its_history(
    client, db, login_as, avisos
):
    como_lucia(login_as)
    appointment_id = reservar(client, a_las(9)).json()["id"]

    app.dependency_overrides[reglas.ahora] = lambda: a_las(9, 40)
    como_administrativo(login_as)

    response = client.post(
        "/turnos/notificaciones-muestra",
        json={"estudio_id": 1, "volumen_ml": 1.5},
    )

    assert response.status_code == 200

    assert (
        response.json()["estado"],
        response.json()["listo_para_retirar"],
    ) == ("ListoParaRetirar", True)

    (sample,) = db.rows("samples")

    assert (sample["study_id"], sample["volume_ml"]) == (1, 1.5)
    assert sample["appointment_id"] == appointment_id
    assert response.json()["muestra_id"] == sample["id"]

    appointment = next(
        item
        for item in db.rows("appointments")
        if item["id"] == appointment_id
    )

    assert appointment["status"] == "Realizado"
    assert appointment["study_id"] == sample["study_id"]
    assert appointment["lab_id"] == 1

    assert estado(db, 1) == "ListoParaRetirar"

    assert historial(db, 1)[-1] == (
        "TurnoSacado",
        "ListoParaRetirar",
        ADMIN_ID,
    )

    assert db.rows("resamplings") == []


def test_the_same_sample_notice_is_not_accepted_twice(client, db, login_as, avisos):
    como_lucia(login_as)
    reservar(client, a_las(9))
    como_administrativo(login_as)
    cuerpo = {"estudio_id": 1, "volumen_ml": 3}
    assert client.post("/turnos/notificaciones-muestra", json=cuerpo).status_code == 200

    r = client.post("/turnos/notificaciones-muestra", json=cuerpo)

    assert r.status_code == 409
    assert r.json()["code"] == "sin_turno_vigente"
    assert "muestra de sangre" in r.json()["detalle"]
    assert len(db.rows("samples")) == 1


def test_a_sample_for_a_study_without_appointment_is_refused_and_nothing_is_written(
    client, db, login_as
):
    como_administrativo(login_as)

    r = client.post("/turnos/notificaciones-muestra", json={"estudio_id": 2, "volumen_ml": 3})

    assert r.status_code == 409
    assert db.rows("samples") == []
    assert estado(db, 2) == "Pagado"


# --- the resampling keeps working on the same tables ---------------------------------------


def test_a_resampling_returns_the_study_and_the_new_booking_resolves_it(
    client, db, login_as, avisos
):
    como_lucia(login_as)

    first_booking = reservar(client, a_las(9))

    assert first_booking.status_code == 201

    first_appointment_id = first_booking.json()["id"]

    app.dependency_overrides[reglas.ahora] = lambda: a_las(9, 40)
    como_administrativo(login_as)

    first_response = client.post(
        "/turnos/notificaciones-muestra",
        json={"estudio_id": 1, "volumen_ml": 3},
    )

    assert first_response.status_code == 200

    (first_sample,) = db.rows("samples")

    first_sample_id = first_sample["id"]

    assert first_sample["appointment_id"] == first_appointment_id

    # Logistics is outside the scope of this isolated test.
    db.rows("studies")[0]["state"] = "EnViajeACorea"

    response = client.post(
        "/turnos/estudios/1/remuestreo-administrativo",
        json={
            "motivo": "mala_calidad_de_muestra",
            "detalle": "Llegó hemolizada",
        },
    )

    assert response.status_code == 200

    assert historial(db, 1)[-1] == (
        "EnViajeACorea",
        "TurnoSacado",
        ADMIN_ID,
    )

    app.dependency_overrides[reglas.ahora] = lambda: AHORA

    como_lucia(login_as)

    (eligible_study,) = client.get("/turnos/habilitados").json()

    assert (
        eligible_study["remuestreo_motivo"]
        == "mala_calidad_de_muestra"
    )

    second_booking = reservar(
        client,
        a_las(9, 15, date(2026, 11, 4)),
        laboratorio=2,
    )

    assert second_booking.status_code == 201

    second_appointment_id = second_booking.json()["id"]

    assert second_appointment_id != first_appointment_id
    assert db.rows("resamplings")[0]["resolved_at"] is not None
    assert len(db.rows("samples")) == 1

    app.dependency_overrides[reglas.ahora] = lambda: a_las(
        9,
        40,
        date(2026, 11, 4),
    )

    como_administrativo(login_as)

    second_response = client.post(
        "/turnos/notificaciones-muestra",
        json={"estudio_id": 1, "volumen_ml": 3.5},
    )

    assert second_response.status_code == 200

    samples = db.rows("samples")

    assert len(samples) == 2

    samples_by_id = {
        sample["id"]: sample
        for sample in samples
    }

    second_sample_id = second_response.json()["muestra_id"]

    assert second_sample_id != first_sample_id

    assert (
        samples_by_id[first_sample_id]["appointment_id"]
        == first_appointment_id
    )

    assert (
        samples_by_id[second_sample_id]["appointment_id"]
        == second_appointment_id
    )

    assert samples_by_id[first_sample_id]["study_id"] == 1
    assert samples_by_id[second_sample_id]["study_id"] == 1

    assert samples_by_id[first_sample_id]["volume_ml"] == 3
    assert samples_by_id[second_sample_id]["volume_ml"] == 3.5

    appointments = {
        appointment["id"]: appointment
        for appointment in db.rows("appointments")
    }

    assert appointments[first_appointment_id]["status"] == "Realizado"
    assert appointments[second_appointment_id]["status"] == "Realizado"

    assert appointments[first_appointment_id]["lab_id"] == 1
    assert appointments[second_appointment_id]["lab_id"] == 2

    assert estado(db, 1) == "ListoParaRetirar"

    assert historial(db, 1)[-1] == (
        "TurnoSacado",
        "ListoParaRetirar",
        ADMIN_ID,
    )
