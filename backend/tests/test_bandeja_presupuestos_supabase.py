"""End-to-end budget tray tests using the persistent repository wiring.

Studies come from the database regardless of the authentication mode.
A study created by the doctor appears in the budget tray and leaves it
after the budget is issued.

The database and external notification service are simulated to keep
the tests isolated from real infrastructure.
"""

import pytest

from app.core.enums import Rol
from app.integrations.avisos import obtener_avisos
from app.main import app
from tests.fake_supabase import FakeSupabase
from tests.fakes import AvisosEspia

ADMIN_ID = "u-admin"
PATIENT_MAIL = "paula.ramos@example.com"
GENES = ["GBA", "GLA", "IDUA"]
TRAY = "/presupuesto_pago/estudios-pendientes"


@pytest.fixture
def db(monkeypatch):
    """A database with one study created by the doctor, the way module 3 leaves it."""
    fake = FakeSupabase(
        users=[
            {"id": ADMIN_ID, "email": "admin@example.com", "role": Rol.ADMINISTRATIVO_LABORATORIO},
            {"id": "u-doctor", "email": "ana.perez@example.com", "role": Rol.MEDICO_TRATANTE},
            {"id": "u-paula", "email": PATIENT_MAIL, "role": Rol.PACIENTE},
        ],
        patients=[
            {
                "id": "9b1f6a52-0c1d-4e62-8f7a-2f0f4a5d9c11",
                "account_user_id": "u-paula",
                "first_name": "Paula",
                "last_name": "Ramos",
            }
        ],
        studies=[
            {
                "id": 4,
                "patient_id": "9b1f6a52-0c1d-4e62-8f7a-2f0f4a5d9c11",
                "requested_by": "u-doctor",
                "state": "Creado",
            }
        ],
        study_genes=[{"study_id": 4, "gene": gene} for gene in GENES],
        study_state_history=[
            {"study_id": 4, "from_state": None, "to_state": "Creado", "changed_by": "u-doctor"}
        ],
    )
    monkeypatch.setattr("app.core.supabase_tables.supabase_admin", fake)
    monkeypatch.setattr("app.modules.consulta_medica.repository.supabase_admin", fake)
    return fake


@pytest.fixture
def avisos():
    espia = AvisosEspia()
    app.dependency_overrides[obtener_avisos] = lambda: espia
    return espia


def names(client) -> list[str]:
    response = client.get(TRAY)
    assert response.status_code == 200, response.text
    return [row["paciente"] for row in response.json()]


def test_a_study_created_in_the_database_shows_up_and_leaves_after_issuing_the_budget(
    client, login_as, monkeypatch, db, avisos
):
    monkeypatch.setattr(
        "app.core.dev_auth.is_enabled",
        lambda: False,
    )

    login_as(
        Rol.ADMINISTRATIVO_LABORATORIO,
        id=ADMIN_ID,
    )

    tray = client.get(TRAY).json()

    assert tray == [
        {
            "id": 4,
            "paciente": "Paula Ramos",
            "cantidad_genes": len(GENES),
        }
    ]

    response = client.post(
        "/presupuesto_pago/estudios/4/presupuesto"
    )

    assert response.status_code == 201, response.text
    assert response.json()["paciente_avisado"] is True
    assert avisos.para(PATIENT_MAIL)

    # Verify that the original budget workflow remains unchanged.
    (budget,) = db.rows("budgets")

    assert budget["study_id"] == 4
    assert budget["issued_by"] == ADMIN_ID
    assert budget["gene_count"] == len(GENES)
    assert names(client) == []

    # Verify the internal notification.
    (notification,) = db.rows("notifications")

    assert notification["user_id"] == "u-paula"
    assert notification["study_id"] == 4
    assert notification["is_read"] is False
    assert "presupuesto" in notification["message"]

    # Verify the external delivery registration.
    (delivery,) = db.rows("notification_deliveries")

    assert delivery["notification_id"] == notification["id"]
    assert delivery["recipient_email"] == PATIENT_MAIL
    assert delivery["idempotency_key"] == "genlab-budget-4-u-paula"
    assert delivery["external_notice_id"] is not None
    assert delivery["status"] == "pendiente"


def test_the_detail_and_a_second_budget_also_go_through_the_database(
    client, login_as, monkeypatch, db, avisos
):
    monkeypatch.setattr("app.core.dev_auth.is_enabled", lambda: False)
    login_as(Rol.ADMINISTRATIVO_LABORATORIO, id=ADMIN_ID)

    detalle = client.get("/presupuesto_pago/estudios/4")
    assert detalle.status_code == 200
    assert detalle.json()["paciente"] == "Paula Ramos"
    assert detalle.json()["genes"] == sorted(GENES)

    client.post("/presupuesto_pago/estudios/4/presupuesto")
    again = client.post("/presupuesto_pago/estudios/4/presupuesto")
    assert again.status_code == 409
    assert len(db.rows("budgets")) == 1
    assert len(db.rows("notifications")) == 1
    assert len(db.rows("notification_deliveries")) == 1


def test_with_dev_auth_the_tray_still_uses_the_database(
    client, login_as, monkeypatch, db
):
    monkeypatch.setattr(
        "app.core.dev_auth.is_enabled",
        lambda: True,
    )

    login_as(
        Rol.ADMINISTRATIVO_LABORATORIO,
        id=ADMIN_ID,
    )

    assert "Paula Ramos" in names(client)
