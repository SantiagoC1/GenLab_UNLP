"""Controles sobre supabase/schema.sql que no necesitan una base: que coincida con los enums del
backend y que ninguna tabla quede abierta."""

import re
from pathlib import Path

import pytest

from app.core.enums import CdssStrategy, EstadoEstudio, Rol

SCHEMA = (Path(__file__).resolve().parents[2] / "supabase" / "schema.sql").read_text(
    encoding="utf-8"
)


def _table(name: str) -> str:
    match = re.search(rf"create table if not exists public\.{name} \((.*?)\n\);", SCHEMA, re.S)
    assert match, f"No está la tabla {name}"
    return match.group(1)


def _allowed_values(table: str, column: str) -> set[str]:
    """Los valores que acepta el CHECK `column in (...)` de esa columna."""
    match = re.search(rf"{column}\s+text[^;,]*?check \({column} in \(([^)]*)\)\)", _table(table))
    assert match, f"{table}.{column} no tiene un CHECK de valores"
    return set(re.findall(r"'([^']+)'", match.group(1)))


def test_user_roles_match_the_enum():
    assert _allowed_values("users", "role") == {rol.value for rol in Rol}


@pytest.mark.parametrize(
    ("table", "column"),
    [
        ("studies", "state"),
        ("study_state_history", "from_state"),
        ("study_state_history", "to_state"),
    ],
)
def test_study_states_match_the_enum(table, column):
    assert _allowed_values(table, column) == {estado.value for estado in EstadoEstudio}


def test_cdss_strategies_match_the_enum():
    match = re.search(
        r"constraint cdss_strategy_valid check \(.*?value in \((.*?)\)\n?\s*\)", SCHEMA, re.S
    )
    assert match, "app_settings no tiene el CHECK cdss_strategy_valid"
    assert set(re.findall(r"'([^']+)'", match.group(1))) == {s.value for s in CdssStrategy}


def test_pompe_urgent_is_a_mark_and_not_a_state():
    assert "pompe_urgent" in _table("studies")
    assert not any("pompe" in value.lower() for value in _allowed_values("studies", "state"))


def test_every_table_has_row_level_security_on():
    tables = re.findall(r"create table if not exists public\.(\w+)", SCHEMA)
    assert tables
    for table in tables:
        enabled = re.search(rf"alter table public\.{table}\s+enable row level security", SCHEMA)
        assert enabled, f"La tabla {table} no tiene RLS activada"


def test_the_public_keys_get_no_access_to_the_tables():
    assert re.search(
        r"revoke all on all tables\s+in schema public from anon, authenticated", SCHEMA
    )


def test_the_appointments_keep_the_reminder_and_the_unique_indexes_of_the_booking():
    migration = SCHEMA[SCHEMA.index("MIGRACIÓN N2") :]
    assert "alter table public.appointments add column if not exists reminder_at" in migration
    assert "add column if not exists reminder_cancelled boolean not null default false" in migration
    # one person per slot (cancelled ones leave the index) and one active appointment per study
    assert re.search(
        r"appointments_one_per_slot\s+on public\.appointments \(lab_id, starts_at\) "
        r"where status <> 'Cancelado'",
        SCHEMA,
    )
    assert re.search(
        r"appointments_one_active_per_study\s+on public\.appointments \(study_id\) "
        r"where status = 'Programado'",
        SCHEMA,
    )


def test_the_seed_of_the_extraction_labs_is_the_one_of_the_demo_data():
    from app.modules.turnos.repositorio_memoria import laboratorios_de_ejemplo

    migration = SCHEMA[SCHEMA.index("MIGRACIÓN N2") :]
    seeded = re.findall(
        r"^\s+\((\d+), '([^']+)', '([^']+)', '([^']+)', (-?[\d.]+), (-?[\d.]+)\),?$",
        migration,
        re.M,
    )
    assert [
        (int(i), nombre, direccion, provincia, float(lat), float(lon))
        for i, nombre, direccion, provincia, lat, lon in seeded
    ] == [
        (lab.id, lab.nombre, lab.direccion, lab.provincia, lab.latitud, lab.longitud)
        for lab in laboratorios_de_ejemplo()
    ]


def test_the_migration_of_the_real_obras_sociales_client_only_adds_columns():
    migration = SCHEMA[SCHEMA.index("MIGRACIÓN obras sociales (cliente real)") :]
    start = migration.index("begin;")
    end = migration.index("commit;", start) + len("commit;")
    body = migration[start:end]
    statements = [line for line in body.splitlines() if line.strip() and not line.startswith("--")]
    assert statements[0] == "begin;" and statements[-1] == "commit;"
    columns = [line for line in statements[1:-1]]
    assert columns and all(
        re.fullmatch(r"alter table public\.authorizations add column if not exists \w+\s+text;", c)
        for c in columns
    )
    assert {c.split()[-2] for c in columns} == {"insurance_id", "authorize_url", "reject_url"}
    # it is copied from PowerShell: nothing but ASCII after the title
    assert body.isascii()


def test_every_function_the_bioinformatics_repository_calls_is_in_the_schema():
    """Que no vuelva a pasar que el backend llame a una función SQL que el repo no versiona."""
    source = (
        Path(__file__).resolve().parents[1] / "app" / "modules" / "bioinformatica" / "repository.py"
    ).read_text(encoding="utf-8")
    called = set(re.findall(r'_execute_rpc\(\s*"(\w+)"', source))

    assert {"attach_study_raw_data", "complete_study_analysis"} <= called
    for name in called:
        assert re.search(rf"CREATE OR REPLACE FUNCTION public\.{name}\(", SCHEMA), (
            f"Falta la función {name} en supabase/schema.sql"
        )
