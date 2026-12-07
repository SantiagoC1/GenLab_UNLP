import os

os.environ.setdefault("SUPABASE_URL", "http://localhost:54321")
os.environ.setdefault("SUPABASE_KEY", "test-anon-key")
os.environ.setdefault("SUPABASE_SERVICE_ROLE_KEY", "test-service-role-key")
# Solo para los tests: la clave real de los tokens va en el .env propio
os.environ.setdefault("SECRET_KEY", "clave-solo-para-los-tests-0123456789-abcdef")
for integration in ("SNOMED", "CDSS", "APIGEN", "FAMILIOGRAMA"):
    os.environ[f"INTEGRACION_{integration}"] = "simulador"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.enums import Rol  # noqa: E402
from app.core.security import get_session_user  # noqa: E402
from app.main import app  # noqa: E402
from app.modules.turnos import remuestreos as modulo_remuestreos  # noqa: E402
from app.modules.turnos.remuestreos import RepositorioRemuestreosEnMemoria  # noqa: E402


@pytest.fixture
def remuestreos() -> RepositorioRemuestreosEnMemoria:
    """The resamplings of the test, in memory: no test touches the real table."""
    repositorio = RepositorioRemuestreosEnMemoria()
    app.dependency_overrides[modulo_remuestreos.obtener_repositorio] = lambda: repositorio
    return repositorio


@pytest.fixture(autouse=True)
def _remuestreos_en_memoria(remuestreos):
    """Every test gets its own empty resamplings, even if it does not ask for them."""
    yield


@pytest.fixture(autouse=True)
def audit_entries(monkeypatch) -> list[dict]:
    """Las entradas de auditoría que guarda el test, sin tocar la base."""
    entries: list[dict] = []
    monkeypatch.setattr("app.modules.auditoria.repository.insert", entries.append)
    return entries


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def login_as():
    """Simula la sesión de un usuario con ese rol, sin pasar por Supabase.

    REUTILIZABLE: los tests de todos los módulos la usan para probar permisos y rutas
    protegidas. Uso: `login_as(Rol.MEDICO_TRATANTE)`; devuelve el usuario simulado, y se pueden
    pisar sus campos (por ejemplo `must_change_password=True`).
    """

    def _login_as(rol: Rol, **fields) -> dict:
        user = {
            "id": "u-sesion",
            "email": "sesion@ejemplo.com",
            "first_name": "Sesión",
            "last_name": "De prueba",
            "role": rol.value,
            "blocked": False,
            "failed_attempts": 0,
            "must_change_password": False,
            **fields,
        }
        app.dependency_overrides[get_session_user] = lambda: user
        return user

    yield _login_as
    app.dependency_overrides.clear()
