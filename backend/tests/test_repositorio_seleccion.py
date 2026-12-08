"""Repository selection must be independent of the authentication mode."""

import pytest

from app.modules.cupones import repositorio as cupones
from app.modules.cupones.repositorio_supabase import (
    RepositorioCuponesSupabase,
    RepositorioMedicosSupabase,
    RepositorioPacientesSupabase,
)
from app.modules.presupuesto_pago import repositorio as estudios
from app.modules.presupuesto_pago.repositorio_supabase import (
    RepositorioEstudiosSupabase,
)
from app.modules.turnos import remuestreos
from app.modules.turnos import repositorio as turnos
from app.modules.turnos.remuestreos import (
    RepositorioRemuestreosSupabase,
)
from app.modules.turnos.repositorio_supabase import (
    RepositorioTurnosSupabase,
)

CASES = [
    (
        estudios.obtener_repositorio,
        RepositorioEstudiosSupabase,
    ),
    (
        cupones.obtener_repositorio,
        RepositorioCuponesSupabase,
    ),
    (
        remuestreos.obtener_repositorio,
        RepositorioRemuestreosSupabase,
    ),
    (
        turnos.obtener_repositorio,
        RepositorioTurnosSupabase,
    ),
    (
        cupones.obtener_repositorio_medicos,
        RepositorioMedicosSupabase,
    ),
    (
        cupones.obtener_repositorio_pacientes,
        RepositorioPacientesSupabase,
    ),
]


@pytest.mark.parametrize(
    ("get_repository", "expected_repository"),
    CASES,
)
@pytest.mark.parametrize("dev_auth_enabled", [True, False])
def test_repository_selection_is_independent_of_dev_auth(
    monkeypatch,
    get_repository,
    expected_repository,
    dev_auth_enabled,
):
    monkeypatch.setattr(
        "app.core.dev_auth.is_enabled",
        lambda: dev_auth_enabled,
    )

    repository = get_repository()

    assert isinstance(repository, expected_repository)
