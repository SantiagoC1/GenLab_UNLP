"""The Supabase repository of the appointments and the samples, against the fake client."""

from datetime import UTC, datetime, timedelta

import pytest

from app.core.errors import BusinessRuleError
from app.modules.turnos.reglas import ARG
from app.modules.turnos.repositorio import (
    AUSENTE,
    CANCELADO,
    PROGRAMADO,
    REALIZADO,
    Recordatorio,
    TurnoOcupado,
)
from app.modules.turnos.repositorio_supabase import RepositorioTurnosSupabase
from tests.fake_supabase import FakeSupabase

AHORA = datetime(2026, 11, 2, 10, 7, tzinfo=ARG)
INICIO = datetime(2026, 11, 3, 9, 15, tzinfo=ARG)


@pytest.fixture
def db(monkeypatch):
    fake = FakeSupabase(
        extraction_labs=[
            {
                "id": 1,
                "name": "Laboratorio uno",
                "address": "Calle 1",
                "province": "Córdoba",
                "latitude": -31.42,
                "longitude": -64.18,
            },
            {
                "id": 2,
                "name": "Laboratorio dos",
                "address": "Calle 2",
                "province": "Salta",
                "latitude": -24.78,
                "longitude": -65.41,
            },
        ]
    )
    monkeypatch.setattr("app.core.supabase_tables.supabase_admin", fake)
    return fake


@pytest.fixture
def repo(db) -> RepositorioTurnosSupabase:
    return RepositorioTurnosSupabase()


def reservar(repo, estudio=1, lab=1, inicio=INICIO):
    return repo.crear_turno(estudio, lab, inicio, AHORA, Recordatorio(inicio - timedelta(hours=24)))


# --- labs ---------------------------------------------------------------------------------


def test_lists_the_labs_and_filters_them_by_province(repo):
    assert [lab.id for lab in repo.listar_laboratorios()] == [1, 2]
    (cordoba,) = repo.listar_laboratorios("Córdoba")
    assert (cordoba.nombre, cordoba.provincia, cordoba.latitud) == (
        "Laboratorio uno",
        "Córdoba",
        -31.42,
    )
    assert repo.obtener_laboratorio(2).direccion == "Calle 2"
    assert repo.obtener_laboratorio(99) is None


# --- booking ------------------------------------------------------------------------------


def test_a_booking_is_saved_with_its_reminder_and_read_back_in_argentine_time(repo, db):
    turno = reservar(repo)

    assert (turno.estudio_id, turno.laboratorio_id, turno.estado) == (1, 1, PROGRAMADO)
    assert turno.inicio == INICIO and turno.inicio.utcoffset() == ARG.utcoffset(None)
    assert turno.recordatorio.enviar_en == INICIO - timedelta(hours=24)
    assert not turno.recordatorio.anulado
    fila = db.rows("appointments")[0]
    assert (fila["study_id"], fila["lab_id"], fila["status"]) == (1, 1, "Programado")
    assert fila["starts_at"] == INICIO.astimezone(UTC).isoformat()
    assert repo.obtener_turno(turno.id).inicio == INICIO
    assert repo.obtener_turno(99) is None


def test_the_same_slot_cannot_be_booked_twice(repo, db):
    reservar(repo, estudio=1)

    with pytest.raises(TurnoOcupado):
        reservar(repo, estudio=2)

    assert len(db.rows("appointments")) == 1


def test_the_same_time_in_another_lab_is_another_slot(repo):
    reservar(repo, estudio=1, lab=1)
    assert reservar(repo, estudio=2, lab=2).laboratorio_id == 2


def test_a_study_cannot_hold_two_programado_appointments(repo, db):
    reservar(repo, estudio=1)

    with pytest.raises(BusinessRuleError) as error:
        reservar(repo, estudio=1, inicio=INICIO + timedelta(minutes=15))

    assert error.value.code == "ya_tiene_turno"
    assert len(db.rows("appointments")) == 1


def test_cancelling_frees_the_slot_for_someone_else(repo):
    primero = reservar(repo, estudio=1)
    cancelado = repo.marcar_turno(primero.id, CANCELADO, anular_recordatorio=True)

    assert cancelado.estado == CANCELADO and cancelado.recordatorio.anulado
    assert repo.ocupados(1, INICIO, INICIO + timedelta(minutes=1)) == set()
    assert reservar(repo, estudio=2).estado == PROGRAMADO


def test_an_appointment_that_is_not_programado_cannot_change_again(repo):
    turno = reservar(repo)
    repo.marcar_turno(turno.id, CANCELADO)

    with pytest.raises(BusinessRuleError) as error:
        repo.marcar_turno(turno.id, AUSENTE)

    assert error.value.code == "turno_no_vigente"
    assert repo.obtener_turno(turno.id).estado == CANCELADO


# --- reading the book ---------------------------------------------------------------------


def test_the_taken_slots_leave_out_the_cancelled_and_the_ones_out_of_range(repo):
    reservar(repo, estudio=1, inicio=INICIO)
    cancelado = reservar(repo, estudio=2, inicio=INICIO + timedelta(minutes=15))
    repo.marcar_turno(cancelado.id, CANCELADO)
    reservar(repo, estudio=3, inicio=INICIO + timedelta(days=1))
    reservar(repo, estudio=4, lab=2, inicio=INICIO)

    dia = datetime(2026, 11, 3, tzinfo=ARG)
    assert repo.ocupados(1, dia, dia + timedelta(days=1)) == {INICIO}
    assert repo.ocupados_de_laboratorios([1, 2, 3], dia, dia + timedelta(days=2)) == {
        1: {INICIO, INICIO + timedelta(days=1)},
        2: {INICIO},
        3: set(),
    }
    assert repo.ocupados_de_laboratorios([], dia, dia + timedelta(days=1)) == {}


def test_the_programado_appointment_of_a_study_and_the_agenda(repo):
    tarde = reservar(repo, estudio=1, inicio=INICIO + timedelta(hours=2))
    temprano = reservar(repo, estudio=2, inicio=INICIO)

    assert repo.turno_vigente_de_estudio(1).id == tarde.id
    assert repo.turno_vigente_de_estudio(9) is None
    assert [t.id for t in repo.listar_programados()] == [temprano.id, tarde.id]

    repo.marcar_turno(tarde.id, REALIZADO, anular_recordatorio=True)
    assert repo.turno_vigente_de_estudio(1) is None
    assert [t.id for t in repo.listar_programados()] == [temprano.id]


def test_counts_the_absences_of_a_study(repo):
    for estudio, minutos in ((1, 0), (1, 15), (2, 30)):
        turno = reservar(repo, estudio=estudio, inicio=INICIO + timedelta(minutes=minutos))
        repo.marcar_turno(turno.id, AUSENTE, anular_recordatorio=True)
        # a new Programado one is allowed again once the previous is not Programado
    assert repo.contar_inasistencias(1) == 2
    assert repo.contar_inasistencias(2) == 1
    assert repo.contar_inasistencias(3) == 0


def test_lists_the_appointments_of_some_studies_newest_first(repo):
    uno = reservar(repo, estudio=1)
    dos = reservar(repo, estudio=2, inicio=INICIO + timedelta(minutes=15))
    reservar(repo, estudio=3, inicio=INICIO + timedelta(minutes=30))

    assert [t.id for t in repo.listar_de_estudios([1, 2])] == [dos.id, uno.id]
    assert repo.listar_de_estudios([]) == []


# --- samples ------------------------------------------------------------------------------


def test_every_sample_is_kept_in_order(repo, db):
    primera = repo.registrar_muestra(1, 3.5, AHORA)
    segunda = repo.registrar_muestra(1, 0.5, AHORA + timedelta(days=7))
    repo.registrar_muestra(2, 4, AHORA)

    assert (primera.estudio_id, primera.volumen_ml, primera.tomada_en) == (1, 3.5, AHORA)
    assert [m.id for m in repo.listar_muestras(1)] == [primera.id, segunda.id]
    assert repo.listar_muestras(9) == []
    assert db.rows("samples")[0]["volume_ml"] == 3.5


def test_a_row_without_reminder_reminds_from_its_creation(repo, db):
    reservar(repo)
    db.rows("appointments")[0]["reminder_at"] = None

    assert repo.listar_programados()[0].recordatorio.enviar_en == AHORA


def test_sample_preserves_its_appointment_reference(repo, db):
    appointment_id = 100

    db.rows("appointments").append(
        {
            "id": appointment_id,
            "study_id": 1,
            "lab_id": 1,
            "starts_at": AHORA.isoformat(),
            "status": "Realizado",
            "created_at": AHORA.isoformat(),
            "reminder_at": None,
            "reminder_cancelled": True,
        }
    )

    sample = repo.registrar_muestra(
        1,
        3.5,
        AHORA,
        appointment_id=appointment_id,
    )

    assert sample.appointment_id == appointment_id

    (stored_sample,) = db.rows("samples")

    assert stored_sample["appointment_id"] == appointment_id
    assert stored_sample["study_id"] == 1

    (retrieved_sample,) = repo.listar_muestras(1)

    assert retrieved_sample.id == sample.id
    assert retrieved_sample.appointment_id == appointment_id
    assert retrieved_sample.estudio_id == 1
    assert retrieved_sample.volumen_ml == 3.5


def test_legacy_sample_without_appointment_can_still_be_retrieved(
    repo, db
):
    db.rows("samples").append(
        {
            "id": 100,
            "study_id": 1,
            "volume_ml": 3.5,
            "taken_at": AHORA.isoformat(),
            "appointment_id": None,
        }
    )

    (sample,) = repo.listar_muestras(1)

    assert sample.id == 100
    assert sample.estudio_id == 1
    assert sample.volumen_ml == 3.5
    assert sample.appointment_id is None