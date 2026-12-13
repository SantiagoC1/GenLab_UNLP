"""El tablero de gerencia sobre el warehouse (GET /tablero-bi/...), sin base de datos."""

import re
from datetime import date
from pathlib import Path
from uuid import UUID

import pytest

from app.core.enums import EstadoEstudio, Rol
from app.modules.tablero_bi import repository, service
from app.modules.tablero_bi.schemas import Filters

ANA = "11111111-1111-4111-8111-111111111111"
BETO = "22222222-2222-4222-8222-222222222222"
FABRY, POMPE = 1, 2


def make_row(study_id, **changes):
    """Una fila de `dw.v_study`: un estudio Fabry pedido por Ana."""
    row = {
        "study_id": study_id,
        "request_date": "2026-11-10",
        "year": 2026,
        "quarter": 4,
        "month": 11,
        "year_month": "2026-11",
        "result_date": None,
        "patient": "Paciente Uno",
        "sex": "mujer",
        "age_group": "18-39",
        "doctor_id": ANA,
        "doctor": "Ana Lopez",
        "province": "Buenos Aires",
        "insurer": "Particular",
        "state": "Creado",
        "state_order": 1,
        "study_count": 1,
        "budget_usd": 1000.0,
        "collected_usd": 0.0,
        "coupon_discount_usd": 0.0,
        "gene_count": 10,
        "days_request_to_result": None,
        "is_pompe_urgent": 0,
        "was_rejected": 0,
        "had_resampling": 0,
        "pathology_ids": [FABRY],
        "pathology_names": ["Fabry"],
    }
    row.update(changes)
    return row


ROWS = [
    make_row(1, collected_usd=900.0, coupon_discount_usd=100.0, state="Pagado", state_order=2),
    make_row(
        2,
        request_date="2026-11-20",
        doctor_id=BETO,
        doctor="Beto Perez",
        insurer="OSDE",
        state="ResultadoDisponible",
        state_order=12,
        days_request_to_result=0.0,
        gene_count=20,
        is_pompe_urgent=1,
        pathology_ids=[FABRY, POMPE],
        pathology_names=["Fabry", "Pompe"],
    ),
    make_row(
        3,
        request_date="2026-12-02",
        year_month="2026-12",
        month=12,
        was_rejected=1,
        had_resampling=1,
        state="ResultadoDisponible",
        state_order=12,
        days_request_to_result=10.0,
        pathology_ids=[POMPE],
        pathology_names=["Pompe"],
    ),
    make_row(4, request_date="2025-12-15", year=2025, year_month="2025-12", month=12),
]


@pytest.fixture
def studies(monkeypatch):
    """El repositorio devuelve `ROWS` y guarda los filtros que recibió."""
    received = []

    def list_studies(filters):
        received.append(filters)
        return list(ROWS)

    monkeypatch.setattr(repository, "list_studies", list_studies)
    return received


def test_metrics_sums_and_averages():
    metrics = service.metrics_of(ROWS)

    assert metrics.studies == 4
    assert metrics.budget_usd == 4000.0
    assert metrics.collected_usd == 900.0
    assert metrics.coupon_discount_usd == 100.0
    assert metrics.pompe_urgent == 1
    assert metrics.avg_genes == 12.5


def test_average_genes_ignores_studies_without_a_budget():
    rows = [make_row(1, gene_count=10), make_row(2, gene_count=None)]

    assert service.metrics_of(rows).avg_genes == 10.0


def test_average_genes_is_none_when_no_study_has_a_budget():
    assert service.metrics_of([make_row(1, gene_count=None)]).avg_genes is None


def test_average_days_counts_a_study_resolved_the_same_day():
    metrics = service.metrics_of(ROWS)

    assert metrics.avg_days_to_result == 5.0


def test_rates_divide_by_the_studies():
    metrics = service.metrics_of(ROWS)

    assert metrics.rejection_rate == 0.25
    assert metrics.resampling_rate == 0.25


def test_metrics_without_studies_have_no_averages_or_rates():
    metrics = service.metrics_of([])

    assert metrics.studies == 0
    assert metrics.avg_days_to_result is None
    assert metrics.rejection_rate is None
    assert metrics.avg_genes is None


def test_group_by_month_is_chronological():
    groups = service.group_rows(ROWS, "month")

    assert [g.key for g in groups] == ["2025-12", "2026-11", "2026-12"]
    assert [g.studies for g in groups] == [1, 2, 1]


def test_group_by_state_follows_the_circuit_order():
    groups = service.group_rows(ROWS, "state")

    assert [g.key for g in groups] == ["Creado", "Pagado", "ResultadoDisponible"]


def test_group_by_doctor_shows_the_name_and_puts_the_busiest_first():
    groups = service.group_rows(ROWS, "doctor")

    assert [(g.key, g.label, g.studies) for g in groups] == [
        (ANA, "Ana Lopez", 3),
        (BETO, "Beto Perez", 1),
    ]


def test_group_by_pathology_counts_a_study_in_each_of_its_pathologies():
    groups = {g.label: g.studies for g in service.group_rows(ROWS, "pathology")}

    assert groups == {"Fabry": 3, "Pompe": 2}
    assert sum(groups.values()) > len(ROWS)


def test_group_by_pathology_with_a_filter_keeps_only_that_pathology():
    groups = service.group_rows(ROWS, "pathology", pathology_id=POMPE)

    assert [g.label for g in groups] == ["Pompe"]


def test_every_grouping_works():
    for group_by in service.GROUPINGS:
        assert service.group_rows(ROWS, group_by)


def test_list_studies_reads_page_after_page(monkeypatch):
    calls = []
    pages = [[{"study_id": 1}, {"study_id": 2}], [{"study_id": 3}]]

    class Query:
        def range(self, start, end):
            calls.append((start, end))
            return self

        def execute(self):
            return type("Response", (), {"data": pages[len(calls) - 1]})()

    monkeypatch.setattr(repository, "PAGE_SIZE", 2)
    monkeypatch.setattr(repository, "_studies_query", lambda filters: Query())

    rows = repository.list_studies(Filters())

    assert [r["study_id"] for r in rows] == [1, 2, 3]
    assert calls == [(0, 1), (2, 3)]


@pytest.mark.parametrize("rol", [Rol.GERENTE_MEDICO, Rol.ADMINISTRADOR_GENERAL])
def test_manager_and_admin_can_read_the_summary(client, login_as, studies, rol):
    login_as(rol)

    response = client.get("/tablero-bi/resumen")

    assert response.status_code == 200
    assert response.json()["studies"] == 4


@pytest.mark.parametrize("rol", [Rol.MEDICO_TRATANTE, Rol.PACIENTE, Rol.TRANSPORTISTA])
def test_other_roles_cannot_read_the_dashboard(client, login_as, studies, rol):
    login_as(rol)

    for path in ("filtros", "resumen", "metricas?agrupar_por=month", "estudios"):
        assert client.get(f"/tablero-bi/{path}").status_code == 403


def test_without_a_session_the_dashboard_is_closed(client, studies):
    assert client.get("/tablero-bi/resumen").status_code == 401


def test_the_filters_reach_the_repository(client, login_as, studies):
    login_as(Rol.GERENTE_MEDICO)

    client.get(f"/tablero-bi/resumen?desde=2026-01-01&hasta=2026-12-31&medico={ANA}&patologia=2")

    assert studies == [
        Filters(
            since=date(2026, 1, 1),
            until=date(2026, 12, 31),
            doctor_id=UUID(ANA),
            pathology_id=POMPE,
        )
    ]


def test_metrics_endpoint_groups_by_the_chosen_dimension(client, login_as, studies):
    login_as(Rol.GERENTE_MEDICO)

    body = client.get("/tablero-bi/metricas?agrupar_por=month").json()

    assert body["group_by"] == "month"
    assert [g["key"] for g in body["groups"]] == ["2025-12", "2026-11", "2026-12"]


def test_an_unknown_dimension_is_a_422_that_lists_the_options(client, login_as, studies):
    login_as(Rol.GERENTE_MEDICO)

    response = client.get("/tablero-bi/metricas?agrupar_por=color")

    assert response.status_code == 422
    assert "month" in response.json()["detalle"]


def test_the_dimension_is_required(client, login_as, studies):
    login_as(Rol.GERENTE_MEDICO)

    assert client.get("/tablero-bi/metricas").status_code == 422


def test_since_after_until_is_a_422(client, login_as, studies):
    login_as(Rol.GERENTE_MEDICO)

    response = client.get("/tablero-bi/resumen?desde=2026-12-31&hasta=2026-01-01")

    assert response.status_code == 422
    assert "desde" in response.json()["detalle"]


def test_studies_come_newest_first_in_pages(client, login_as, studies):
    login_as(Rol.GERENTE_MEDICO)

    body = client.get("/tablero-bi/estudios?limite=2&desde_fila=1").json()

    assert body["total"] == 4
    assert [item["study_id"] for item in body["items"]] == [2, 1]


@pytest.mark.parametrize("query", ["limite=0", "limite=201", "desde_fila=-1"])
def test_the_page_limits_are_checked(client, login_as, studies, query):
    login_as(Rol.GERENTE_MEDICO)

    assert client.get(f"/tablero-bi/estudios?{query}").status_code == 422


def test_filter_options_list_doctors_and_pathologies(client, login_as, monkeypatch):
    login_as(Rol.GERENTE_MEDICO)
    monkeypatch.setattr(
        repository, "list_doctors", lambda: [{"user_id": ANA, "full_name": "Ana Lopez"}]
    )
    monkeypatch.setattr(
        repository, "list_pathologies", lambda: [{"pathology_id": 1, "name": "Fabry"}]
    )

    body = client.get("/tablero-bi/filtros").json()

    assert body == {
        "doctors": [{"id": ANA, "name": "Ana Lopez"}],
        "pathologies": [{"id": "1", "name": "Fabry"}],
    }


class RecordingQuery:
    """Una consulta de PostgREST falsa que anota cada llamada que recibe."""

    def __init__(self, calls):
        self.calls = calls

    def __getattr__(self, method):
        def record(*args):
            self.calls.append((method, *args))
            return self

        return record


def test_the_query_reads_the_dw_view_and_applies_every_filter(monkeypatch):
    calls = []

    class Client:
        def schema(self, name):
            calls.append(("schema", name))
            return self

        def table(self, name):
            calls.append(("table", name))
            return RecordingQuery(calls)

    monkeypatch.setattr(repository, "supabase_admin", Client())
    filters = Filters(
        since=date(2026, 1, 1), until=date(2026, 12, 31), doctor_id=UUID(ANA), pathology_id=POMPE
    )

    repository._studies_query(filters)

    assert ("schema", "dw") in calls
    assert ("table", "v_study") in calls
    assert ("order", "study_id") in calls
    assert ("gte", "request_date", "2026-01-01") in calls
    assert ("lte", "request_date", "2026-12-31") in calls
    assert ("eq", "doctor_id", ANA) in calls
    assert ("contains", "pathology_ids", [POMPE]) in calls


def test_the_query_without_filters_adds_none(monkeypatch):
    calls = []

    class Client:
        def schema(self, name):
            return self

        def table(self, name):
            return RecordingQuery(calls)

    monkeypatch.setattr(repository, "supabase_admin", Client())

    repository._studies_query(Filters())

    assert [call[0] for call in calls] == ["select", "order"]


@pytest.mark.parametrize("query", ["medico=abc", "patologia=0", "patologia=99999999999"])
def test_invalid_filters_are_a_422(client, login_as, studies, query):
    login_as(Rol.GERENTE_MEDICO)

    assert client.get(f"/tablero-bi/resumen?{query}").status_code == 422


def test_the_warehouse_states_match_the_enum():
    sql = (Path(__file__).resolve().parents[2] / "supabase" / "warehouse.sql").read_text(
        encoding="utf-8"
    )
    block = re.search(r"insert into dw\.dim_state.*?values(.*?)on conflict", sql, re.S).group(1)
    states = re.findall(r"\('(\w+)', (\d+)\)", block)

    assert [state for state, _order in states] == [e.value for e in EstadoEstudio]
    assert [int(order) for _state, order in states] == list(range(1, len(states) + 1))


def test_last_load_reports_when_and_how_many(client, login_as, monkeypatch):
    login_as(Rol.GERENTE_MEDICO)
    monkeypatch.setattr(
        repository,
        "last_load",
        lambda: {"loaded_at": "2026-12-13T20:30:00+00:00", "study_count": 86},
    )

    body = client.get("/tablero-bi/ultima-carga").json()

    assert body == {"loaded_at": "2026-12-13T20:30:00Z", "studies": 86}


def test_last_load_is_empty_when_the_warehouse_was_never_loaded(client, login_as, monkeypatch):
    login_as(Rol.GERENTE_MEDICO)
    monkeypatch.setattr(repository, "last_load", lambda: None)

    assert client.get("/tablero-bi/ultima-carga").json() == {"loaded_at": None, "studies": None}


def test_only_manager_and_admin_can_read_the_last_load(client, login_as, monkeypatch):
    monkeypatch.setattr(repository, "last_load", lambda: None)
    login_as(Rol.MEDICO_TRATANTE)

    assert client.get("/tablero-bi/ultima-carga").status_code == 403


def test_the_load_is_logged_by_refresh():
    sql = (Path(__file__).parents[2] / "supabase" / "warehouse.sql").read_text(encoding="utf-8")

    assert "create table if not exists dw.load_log" in sql
    assert "insert into dw.load_log" in sql
