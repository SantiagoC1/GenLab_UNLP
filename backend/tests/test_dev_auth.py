import pytest
from uuid import NAMESPACE_DNS, uuid5
from starlette.requests import Request

from app import dev_demo
from app.core import dev_auth, security
from app.core.config import Settings, get_settings
from app.core.dev_auth import ROLE_HEADER, USER_HEADER
from app.main import app
from app.modules.presupuesto_pago.repositorio import obtener_repositorio
from app.modules.presupuesto_pago.repositorio_memoria import RepositorioEstudiosEnMemoria


TRAY = "/presupuesto_pago/estudios-pendientes"


# --- Fixtures -------------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def aislar_configuracion(monkeypatch):
    """Independiza las pruebas de la configuración local del .env."""
    settings = get_settings()

    monkeypatch.setattr(settings, "dev_auth", False)
    monkeypatch.setattr(settings, "dev_seed_demo", False)


@pytest.fixture(autouse=True)
def usuarios_persistidos_simulados(monkeypatch):
    """Simula exclusivamente el repositorio de usuarios durante los tests."""

    cuentas = {
        "admin.demo@example.com": "administrador_general",
        "administrativo.demo@example.com": "administrativo_laboratorio",
        "bioinformatico.demo@example.com": "bioinformatico",
        "gerente.demo@example.com": "gerente_medico",
        "medico.demo@example.com": "medico_tratante",
        "paciente.demo@example.com": "paciente",
        "transportista.demo@example.com": "transportista",
        "martin.gomez@example.com": "paciente",
    }

    usuarios = {
        email: {
            "id": str(uuid5(NAMESPACE_DNS, email)),
            "email": email,
            "first_name": "Usuario",
            "last_name": "De prueba",
            "role": rol,
            "approved": True,
            "blocked": False,
            "failed_attempts": 0,
            "must_change_password": True,
            "province": "Buenos Aires",
        }
        for email, rol in cuentas.items()
    }

    def buscar_usuario(email):
        usuario = usuarios.get(email.strip().lower())
        return dict(usuario) if usuario else None

    monkeypatch.setattr(
        dev_auth.user_repository,
        "find_by_email",
        buscar_usuario,
    )

    return usuarios


@pytest.fixture
def estudios():
    repositorio = RepositorioEstudiosEnMemoria()
    app.dependency_overrides[obtener_repositorio] = lambda: repositorio
    yield repositorio
    app.dependency_overrides.clear()


@pytest.fixture
def dev_auth_on(monkeypatch):
    monkeypatch.setattr(get_settings(), "dev_auth", True)


def con_rol(rol, usuario=None):
    headers = {ROLE_HEADER: rol}

    if usuario:
        headers[USER_HEADER] = usuario

    return headers


def pedido(headers: dict[str, str]) -> Request:
    scope = {
        "type": "http",
        "headers": [
            (k.lower().encode(), v.encode())
            for k, v in headers.items()
        ],
    }

    return Request(scope)


# --- Configuración desactivada ---------------------------------------------------------------


def test_por_defecto_esta_apagado(monkeypatch):
    monkeypatch.delenv("DEV_AUTH", raising=False)

    assert Settings(_env_file=None).dev_auth is False


@pytest.mark.parametrize("valor", ["false", "False", "0"])
def test_con_false_queda_apagado(monkeypatch, valor):
    monkeypatch.setenv("DEV_AUTH", valor)

    assert Settings(_env_file=None).dev_auth is False


def test_con_true_se_enciende(monkeypatch):
    monkeypatch.setenv("DEV_AUTH", "true")

    assert Settings(_env_file=None).dev_auth is True


def test_apagado_el_encabezado_se_ignora(client, estudios):
    assert get_settings().dev_auth is False

    r = client.get(
        TRAY,
        headers=con_rol("administrativo_laboratorio"),
    )

    assert r.status_code == 401
    assert r.json()["code"] == "invalid_session"


def test_authenticated_patient_cannot_impersonate_another_role_when_dev_auth_is_disabled(
    client, estudios, monkeypatch
):
    """Development headers must not override an authenticated patient's role."""
    assert get_settings().dev_auth is False

    patient = {
        "id": "u-paciente",
        "email": "paciente@example.com",
        "role": "paciente",
        "approved": True,
        "blocked": False,
        "failed_attempts": 0,
        "must_change_password": False,
    }

    monkeypatch.setattr(
        security.user_repository,
        "find_by_id",
        lambda _id: patient,
    )

    headers = {
        "Authorization": f"Bearer {security.create_session_token('u-paciente')}",
        **con_rol(
            "administrativo_laboratorio",
            "alguien.mas@example.com",
        ),
    }

    response = client.get(TRAY, headers=headers)

    assert response.status_code == 403
    assert get_settings().dev_auth is False
    assert dev_auth.user_from_request(pedido(headers)) is None


def test_apagado_no_se_cargan_datos_de_demostracion(
    monkeypatch, estudios
):
    monkeypatch.setattr(
        dev_demo,
        "obtener_repositorio",
        lambda: estudios,
    )

    assert dev_demo.seed_demo() is False
    assert not estudios.obtener(1).tiene_presupuesto


def test_apagado_el_pedido_no_arma_ninguna_sesion():
    assert dev_auth.user_from_request(
        pedido(con_rol("paciente"))
    ) is None


# --- Configuración activada ------------------------------------------------------------------


def test_encendido_el_encabezado_arma_la_sesion_con_ese_rol(
    client, estudios, dev_auth_on
):
    response = client.get(
        TRAY,
        headers=con_rol("administrativo_laboratorio"),
    )

    assert response.status_code == 200


def test_encendido_el_rol_se_respeta_y_los_permisos_siguen_valiendo(
    client, estudios, dev_auth_on
):
    response = client.get(
        TRAY,
        headers=con_rol("paciente"),
    )

    assert response.status_code == 403


def test_encendido_sin_encabezado_o_con_un_rol_inventado_sigue_el_401(
    client, estudios, dev_auth_on
):
    assert client.get(TRAY).status_code == 401

    assert client.get(
        TRAY,
        headers=con_rol("superusuario"),
    ).status_code == 401


def test_encendido_el_paciente_y_el_medico_usan_las_cuentas_de_la_demostracion(
    dev_auth_on
):
    paciente = dev_auth.user_from_request(
        pedido(con_rol("paciente"))
    )

    medico = dev_auth.user_from_request(
        pedido(con_rol("medico_tratante"))
    )

    assert paciente["email"] == "paciente.demo@example.com"
    assert paciente["role"] == "paciente"

    assert medico["email"] == "medico.demo@example.com"
    assert medico["role"] == "medico_tratante"


def test_el_resto_de_los_roles_tiene_una_cuenta_propia(dev_auth_on):
    usuario = dev_auth.user_from_request(
        pedido(con_rol("transportista"))
    )

    assert usuario["email"] == "transportista.demo@example.com"
    assert usuario["role"] == "transportista"
    assert usuario["must_change_password"] is False
    assert usuario["blocked"] is False


def test_x_dev_user_cambia_la_cuenta_de_la_sesion(dev_auth_on):
    usuario = dev_auth.user_from_request(
        pedido(
            con_rol(
                "paciente",
                "martin.gomez@example.com",
            )
        )
    )

    assert usuario["email"] == "martin.gomez@example.com"
    assert usuario["role"] == "paciente"


def test_encendido_carga_los_datos_de_demostracion(
    monkeypatch, estudios, dev_auth_on
):
    monkeypatch.setattr(
        get_settings(),
        "dev_seed_demo",
        True,
    )

    monkeypatch.setattr(
        dev_demo,
        "obtener_repositorio",
        lambda: estudios,
    )

    assert dev_demo.seed_demo() is True

    assert estudios.obtener(1).presupuesto_importe_usd == 500
    assert estudios.obtener(2).presupuesto_importe_usd == 590
    assert not estudios.obtener(3).tiene_presupuesto

    dev_demo.seed_demo()

    assert estudios.obtener(1).presupuesto_importe_usd == 500


def test_apagar_de_nuevo_vuelve_a_pedir_la_sesion(
    client, estudios, monkeypatch
):
    monkeypatch.setattr(get_settings(), "dev_auth", True)

    assert client.get(
        TRAY,
        headers=con_rol("administrativo_laboratorio"),
    ).status_code == 200

    monkeypatch.setattr(get_settings(), "dev_auth", False)

    assert client.get(
        TRAY,
        headers=con_rol("administrativo_laboratorio"),
    ).status_code == 401


# --- Nuevas pruebas de usuarios persistidos --------------------------------------------------


def test_usuario_inexistente_es_rechazado(
    client, estudios, dev_auth_on
):
    response = client.get(
        TRAY,
        headers=con_rol(
            "administrativo_laboratorio",
            "inexistente@example.com",
        ),
    )

    assert response.status_code == 401


def test_usuario_de_otro_rol_es_rechazado(
    client, estudios, dev_auth_on
):
    response = client.get(
        TRAY,
        headers=con_rol(
            "administrativo_laboratorio",
            "paciente.demo@example.com",
        ),
    )

    assert response.status_code == 403


def test_usuario_bloqueado_es_rechazado(
    client,
    estudios,
    dev_auth_on,
    usuarios_persistidos_simulados,
):
    usuarios_persistidos_simulados[
        "administrativo.demo@example.com"
    ]["blocked"] = True

    response = client.get(
        TRAY,
        headers=con_rol("administrativo_laboratorio"),
    )

    assert response.status_code == 401


def test_acceso_dev_no_modifica_el_usuario_persistido(
    dev_auth_on,
    usuarios_persistidos_simulados,
):
    usuario = dev_auth.user_from_request(
        pedido(con_rol("transportista"))
    )

    assert usuario["must_change_password"] is False

    assert usuarios_persistidos_simulados[
        "transportista.demo@example.com"
    ]["must_change_password"] is True


def test_dev_auth_no_carga_datos_demo_automaticamente(
    monkeypatch, estudios, dev_auth_on
):
    monkeypatch.setattr(
        dev_demo,
        "obtener_repositorio",
        lambda: estudios,
    )

    assert get_settings().dev_seed_demo is False
    assert dev_demo.seed_demo() is False
    assert not estudios.obtener(1).tiene_presupuesto


def test_dev_seed_demo_no_funciona_sin_dev_auth(
    monkeypatch, estudios
):
    monkeypatch.setattr(
        get_settings(),
        "dev_seed_demo",
        True,
    )

    monkeypatch.setattr(
        dev_demo,
        "obtener_repositorio",
        lambda: estudios,
    )

    assert get_settings().dev_auth is False
    assert dev_demo.seed_demo() is False
    assert not estudios.obtener(1).tiene_presupuesto