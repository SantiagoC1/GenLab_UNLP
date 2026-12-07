import pytest
from postgrest.exceptions import APIError

from app.modules.consulta_medica import repository
from tests.fake_supabase import FakeQuery, FakeSupabase


STUDY_ID = 1
CARRIER_ID = "carrier-1"

INITIAL_STATE = "ListoParaRetirar"
TARGET_STATE = "EnCaminoAlLaboratorioCentral"


@pytest.fixture
def db(monkeypatch):
    database = FakeSupabase(
        studies=[
            {
                "id": STUDY_ID,
                "state": INITIAL_STATE,
                "state_changed_at": (
                    "2026-12-03T10:00:00+00:00"
                ),
                "batch_id": None,
                "pompe_urgent": False,
            }
        ],
        study_state_history=[],
    )

    monkeypatch.setattr(
        repository,
        "supabase_admin",
        database,
    )

    return database


def test_valid_transition_updates_study(db):
    result = repository.change_study_state(
        STUDY_ID,
        INITIAL_STATE,
        TARGET_STATE,
        CARRIER_ID,
    )

    assert result is not None
    assert result["id"] == STUDY_ID
    assert result["state"] == TARGET_STATE

    study = db.rows("studies")[0]

    assert study["state"] == TARGET_STATE
    assert study["batch_id"] is None
    assert study["pompe_urgent"] is False


def test_transition_registers_history(db):
    repository.change_study_state(
        STUDY_ID,
        INITIAL_STATE,
        TARGET_STATE,
        CARRIER_ID,
    )

    history = db.rows("study_state_history")

    assert len(history) == 1

    assert history[0]["study_id"] == STUDY_ID
    assert history[0]["from_state"] == INITIAL_STATE
    assert history[0]["to_state"] == TARGET_STATE
    assert history[0]["changed_by"] == CARRIER_ID


def test_study_and_history_share_timestamp(db):
    repository.change_study_state(
        STUDY_ID,
        INITIAL_STATE,
        TARGET_STATE,
        CARRIER_ID,
    )

    study = db.rows("studies")[0]
    history = db.rows("study_state_history")[0]

    assert (
        study["state_changed_at"]
        == history["changed_at"]
    )


def test_stale_state_returns_none(db):
    repository.change_study_state(
        STUDY_ID,
        INITIAL_STATE,
        TARGET_STATE,
        CARRIER_ID,
    )

    result = repository.change_study_state(
        STUDY_ID,
        INITIAL_STATE,
        TARGET_STATE,
        CARRIER_ID,
    )

    assert result is None
    assert len(db.rows("study_state_history")) == 1


def test_missing_study_returns_none(db):
    result = repository.change_study_state(
        999,
        INITIAL_STATE,
        TARGET_STATE,
        CARRIER_ID,
    )

    assert result is None
    assert db.rows("study_state_history") == []


def test_invalid_transition_is_rejected(db):
    with pytest.raises(APIError) as error:
        repository.change_study_state(
            STUDY_ID,
            INITIAL_STATE,
            "ResultadoDisponible",
            CARRIER_ID,
        )

    assert error.value.code == "P0001"

    assert db.rows("studies")[0]["state"] == INITIAL_STATE
    assert db.rows("study_state_history") == []


def test_external_event_accepts_null_actor(db):
    result = repository.change_study_state(
        STUDY_ID,
        INITIAL_STATE,
        TARGET_STATE,
        None,
    )

    assert result is not None

    history = db.rows("study_state_history")

    assert len(history) == 1
    assert history[0]["changed_by"] is None


def test_history_failure_rolls_back_study(
    db,
    monkeypatch,
):
    original_study = dict(
        db.rows("studies")[0]
    )

    original_execute = FakeQuery.execute

    def failing_execute(query):
        if (
            query.name == "study_state_history"
            and query.mode == "insert"
        ):
            raise APIError(
                {
                    "message": "Forced history insertion failure",
                    "code": "23503",
                    "details": None,
                    "hint": None,
                }
            )

        return original_execute(query)

    monkeypatch.setattr(
        FakeQuery,
        "execute",
        failing_execute,
    )

    with pytest.raises(APIError):
        repository.change_study_state(
            STUDY_ID,
            INITIAL_STATE,
            TARGET_STATE,
            CARRIER_ID,
        )

    assert db.rows("studies")[0] == original_study
    assert db.rows("study_state_history") == []


def test_unsupported_rpc_is_rejected(db):
    with pytest.raises(NotImplementedError):
        db.rpc(
            "unsupported_function",
            {},
        ).execute()