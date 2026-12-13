from datetime import UTC, datetime
from unittest.mock import Mock
from urllib.parse import quote

import pytest

from app.core.enums import EstadoEstudio, Rol
from app.integrations.avisos import AvisosSimulador, obtener_avisos
from app.integrations.obras_sociales import obtener_obras_sociales
from app.main import app
from app.modules.avisos.repositorio import Destinatario
from app.modules.avisos.repositorio_memoria import (
    RepositorioAvisosEnMemoria,
)
from app.modules.avisos.servicio import (
    PersistentStudyNotifications,
    ServicioAvisos,
)
from app.modules.presupuesto_pago.repositorio import obtener_repositorio
from app.modules.presupuesto_pago.repositorio_memoria import RepositorioEstudiosEnMemoria
from tests.fakes import AvisosEspia, ObrasSocialesFalsa

LUCIA = "lucia.fernandez@example.com"
PDF = b"%PDF-1.4 demanda judicial de ejemplo"
HEADERS = {"Content-Type": "application/pdf"}


@pytest.fixture
def entorno(client, login_as):
    """Lucía's study was rejected by OSDE."""
    repositorio = RepositorioEstudiosEnMemoria()
    avisos = AvisosEspia()
    app.dependency_overrides[obtener_repositorio] = lambda: repositorio
    app.dependency_overrides[obtener_avisos] = lambda: avisos
    app.dependency_overrides[obtener_obras_sociales] = ObrasSocialesFalsa
    repositorio.guardar_presupuesto(1, 500, datetime.now(UTC))
    repositorio.guardar_presupuesto(2, 590, datetime.now(UTC))
    login_as(Rol.PACIENTE, email=LUCIA)
    client.post("/presupuesto_pago/mis-estudios/1/cobertura", json={"obra_social": "OSDE"})
    login_as(Rol.ADMINISTRATIVO_LABORATORIO)
    client.post(
        "/presupuesto_pago/estudios/1/autorizacion",
        json={"resultado": "Rechazado", "motivo": "No cubre estudios genéticos."},
    )
    avisos.enviados.clear()
    login_as(Rol.PACIENTE, email=LUCIA)
    return repositorio, avisos


def enviar(client, contenido=PDF, estudio=1, headers=None):
    return client.post(
        f"/presupuesto_pago/mis-estudios/{estudio}/demanda",
        content=contenido,
        headers=headers or HEADERS,
    )


def test_el_paciente_ve_el_motivo_del_rechazo(client, entorno):
    estudio = client.get("/presupuesto_pago/mis-estudios").json()[0]
    assert estudio["estado"] == "Rechazado"
    assert estudio["cobertura"]["motivo_rechazo"] == "No cubre estudios genéticos."
    assert estudio["cobertura"]["demanda_enviada"] is False


def test_adjuntar_la_demanda_la_asocia_al_estudio_y_avisa_al_administrativo(client, entorno):
    repositorio, avisos = entorno
    r = enviar(client, headers=HEADERS | {"X-Nombre-Archivo": quote("fallo judicial.pdf")})
    assert r.status_code == 201
    assert r.json()["demanda_nombre"] == "fallo judicial.pdf"
    assert r.json()["administrativo_avisado"] is True
    assert r.json()["estado"] == "Rechazado"  # stays Rechazado until the new answer
    assert repositorio.obtener(1).cobertura.demanda == PDF
    assert "reautorización" in avisos.enviados[0][2]
    assert client.get("/presupuesto_pago/mis-estudios").json()[0]["cobertura"]["demanda_enviada"]


@pytest.mark.parametrize(
    "contenido",
    [b"esto es un texto", b"\x89PNG\r\n\x1a\n imagen", b"<html>%PDF-</html>"],
)
def test_un_archivo_que_no_es_pdf_se_rechaza(client, entorno, contenido):
    r = enviar(client, contenido)
    assert r.status_code == 422
    assert r.json()["code"] == "archivo_no_pdf"
    assert entorno[0].obtener(1).cobertura.demanda is None


def test_un_archivo_vacio_o_demasiado_grande_se_rechaza(client, entorno):
    assert enviar(client, b"").status_code == 422
    assert enviar(client, b"%PDF-" + b"0" * (5 * 1024 * 1024)).status_code == 413


def test_solo_se_adjunta_la_demanda_de_un_estudio_rechazado(client, entorno, login_as):
    login_as(Rol.PACIENTE, email="martin.gomez@example.com")
    r = enviar(client, estudio=2)
    assert r.status_code == 409
    assert r.json()["code"] == "estudio_no_rechazado"


def test_no_se_envia_dos_demandas_a_la_vez(client, entorno):
    enviar(client)
    r = enviar(client)
    assert r.status_code == 409
    assert r.json()["code"] == "demanda_ya_enviada"


def test_el_estudio_de_otro_paciente_da_404(client, entorno, login_as):
    login_as(Rol.PACIENTE, email="martin.gomez@example.com")
    assert enviar(client).status_code == 404


def test_el_administrativo_descarga_la_demanda_y_registra_la_nueva_respuesta(
    client, entorno, login_as
):
    repositorio, avisos = entorno
    enviar(client)
    login_as(Rol.ADMINISTRATIVO_LABORATORIO)

    pendientes = client.get("/presupuesto_pago/autorizaciones-pendientes").json()
    assert [(p["estudio_id"], p["con_demanda"], p["estado_estudio"]) for p in pendientes] == [
        (1, True, "Rechazado")
    ]
    assert pendientes[0]["motivo_rechazo"] == "No cubre estudios genéticos."

    descarga = client.get("/presupuesto_pago/estudios/1/demanda")
    assert descarga.status_code == 200
    assert descarga.headers["content-type"] == "application/pdf"
    assert descarga.content == PDF

    r = client.post("/presupuesto_pago/estudios/1/autorizacion", json={"resultado": "Autorizado"})
    assert r.status_code == 200
    assert r.json()["estado"] == "Autorizado"
    assert repositorio.obtener(1).estado == EstadoEstudio.AUTORIZADO
    assert len(repositorio.asientos) == 1
    assert client.get("/presupuesto_pago/autorizaciones-pendientes").json() == []
    assert client.get("/presupuesto_pago/estudios/1/demanda").status_code == 404


def test_si_la_obra_social_rechaza_de_nuevo_el_paciente_puede_adjuntar_otra_demanda(
    client, entorno, login_as
):
    repositorio, _ = entorno
    enviar(client)
    login_as(Rol.ADMINISTRATIVO_LABORATORIO)
    r = client.post(
        "/presupuesto_pago/estudios/1/autorizacion",
        json={"resultado": "Rechazado", "motivo": "Apelación en trámite."},
    )
    assert r.status_code == 200
    assert repositorio.obtener(1).estado == EstadoEstudio.RECHAZADO
    assert repositorio.obtener(1).cobertura.motivo_rechazo == "Apelación en trámite."
    assert client.get("/presupuesto_pago/autorizaciones-pendientes").json() == []

    login_as(Rol.PACIENTE, email=LUCIA)
    assert enviar(client).status_code == 201


def test_sin_demanda_un_estudio_rechazado_no_espera_respuesta(client, entorno, login_as):
    login_as(Rol.ADMINISTRATIVO_LABORATORIO)
    assert client.get("/presupuesto_pago/autorizaciones-pendientes").json() == []
    r = client.post("/presupuesto_pago/estudios/1/autorizacion", json={"resultado": "Autorizado"})
    assert r.status_code == 409


def test_los_permisos_de_la_demanda(client, entorno, login_as):
    login_as(Rol.ADMINISTRATIVO_LABORATORIO)
    assert enviar(client).status_code == 403
    login_as(Rol.PACIENTE, email=LUCIA)
    enviar(client)
    assert client.get("/presupuesto_pago/estudios/1/demanda").status_code == 403


# --- Persistent court decision notifications -------------------------------


@pytest.fixture
def persistent_demand_notifications(entorno):
    studies, _ = entorno

    recipients = [
        Destinatario(
            id="admin-1",
            email="admin1@example.com",
            rol=Rol.ADMINISTRATIVO_LABORATORIO,
            bloqueado=False,
        ),
        Destinatario(
            id="admin-2",
            email="admin2@example.com",
            rol=Rol.ADMINISTRATIVO_LABORATORIO,
            bloqueado=False,
        ),
        Destinatario(
            id="admin-blocked",
            email="blocked@example.com",
            rol=Rol.ADMINISTRATIVO_LABORATORIO,
            bloqueado=True,
        ),
        Destinatario(
            id="patient-1",
            email=LUCIA,
            rol=Rol.PACIENTE,
            bloqueado=False,
        ),
        Destinatario(
            id="doctor-1",
            email="doctor@example.com",
            rol=Rol.MEDICO_TRATANTE,
            bloqueado=False,
        ),
        Destinatario(
            id="general-admin",
            email="general@example.com",
            rol=Rol.ADMINISTRADOR_GENERAL,
            bloqueado=False,
        ),
    ]

    repository = RepositorioAvisosEnMemoria(
        usuarios=recipients,
    )

    integration = AvisosSimulador()

    service = ServicioAvisos(
        repositorio=repository,
        integracion=integration,
    )

    adapter = PersistentStudyNotifications(service)

    app.dependency_overrides[obtener_avisos] = lambda: adapter

    return studies, repository, integration


def test_court_decision_notifies_all_active_administrative_users(
    client,
    persistent_demand_notifications,
):
    studies, repository, _ = persistent_demand_notifications

    response = enviar(client)

    assert response.status_code == 201
    assert response.json()["administrativo_avisado"] is True

    study = studies.obtener(1)

    assert study.estado == EstadoEstudio.RECHAZADO
    assert study.cobertura.demanda == PDF

    for user_id in ("admin-1", "admin-2"):
        notifications = repository.listar_notificaciones(user_id)

        assert len(notifications) == 1

        notification = notifications[0]

        assert notification.usuario_id == user_id
        assert notification.estudio_id == 1
        assert notification.leida is False
        assert "reautorización" in notification.mensaje


def test_court_decision_does_not_notify_blocked_users_or_other_roles(
    client,
    persistent_demand_notifications,
):
    _, repository, _ = persistent_demand_notifications

    response = enviar(client)

    assert response.status_code == 201

    for user_id in (
        "admin-blocked",
        "patient-1",
        "doctor-1",
        "general-admin",
    ):
        assert repository.listar_notificaciones(user_id) == []


def test_court_decision_does_not_send_external_emails(
    client,
    persistent_demand_notifications,
):
    _, repository, integration = persistent_demand_notifications

    integration.crear_aviso = Mock(wraps=integration.crear_aviso)

    integration.enviar_aviso = Mock(wraps=integration.enviar_aviso)

    response = enviar(client)

    assert response.status_code == 201
    assert response.json()["administrativo_avisado"] is True

    assert repository.envios == {}

    integration.crear_aviso.assert_not_called()
    integration.enviar_aviso.assert_not_called()


def test_repeated_court_decision_does_not_duplicate_notifications(
    client,
    persistent_demand_notifications,
):
    _, repository, _ = persistent_demand_notifications

    first = enviar(client)
    second = enviar(client)

    assert first.status_code == 201
    assert second.status_code == 409
    assert second.json()["code"] == "demanda_ya_enviada"

    for user_id in ("admin-1", "admin-2"):
        assert len(repository.listar_notificaciones(user_id)) == 1


def test_invalid_court_decision_creates_no_notifications(
    client,
    persistent_demand_notifications,
):
    studies, repository, _ = persistent_demand_notifications

    response = enviar(
        client,
        contenido=b"Invalid PDF content.",
    )

    assert response.status_code == 422
    assert studies.obtener(1).cobertura.demanda is None

    for user_id in ("admin-1", "admin-2"):
        assert repository.listar_notificaciones(user_id) == []


def test_another_patients_court_decision_creates_no_notifications(
    client,
    login_as,
    persistent_demand_notifications,
):
    _, repository, _ = persistent_demand_notifications

    login_as(
        Rol.PACIENTE,
        email="martin.gomez@example.com",
    )

    response = enviar(client)

    assert response.status_code == 404

    for user_id in ("admin-1", "admin-2"):
        assert repository.listar_notificaciones(user_id) == []


def test_unauthorized_court_decision_creates_no_notifications(
    client,
    login_as,
    persistent_demand_notifications,
):
    _, repository, _ = persistent_demand_notifications

    login_as(Rol.ADMINISTRATIVO_LABORATORIO)

    response = enviar(client)

    assert response.status_code == 403

    for user_id in ("admin-1", "admin-2"):
        assert repository.listar_notificaciones(user_id) == []


def test_court_decision_is_preserved_without_active_administrative_users(
    client,
    persistent_demand_notifications,
):
    studies, repository, _ = persistent_demand_notifications

    repository.listar_usuarios_por_rol = Mock(return_value=[])

    response = enviar(client)

    assert response.status_code == 201
    assert response.json()["administrativo_avisado"] is False

    study = studies.obtener(1)

    assert study.estado == EstadoEstudio.RECHAZADO
    assert study.cobertura.demanda == PDF


def test_court_decision_survives_notification_failure(
    client,
    persistent_demand_notifications,
):
    studies, repository, _ = persistent_demand_notifications

    repository.crear_notificacion = Mock(
        side_effect=ConnectionError("Notification repository unavailable.")
    )

    response = enviar(client)

    assert response.status_code == 201
    assert response.json()["administrativo_avisado"] is False

    study = studies.obtener(1)

    assert study.estado == EstadoEstudio.RECHAZADO
    assert study.cobertura.demanda == PDF

    assert repository.crear_notificacion.call_count == 2


def test_notification_failure_does_not_prevent_notifying_other_users(
    client,
    persistent_demand_notifications,
):
    studies, repository, _ = persistent_demand_notifications

    original_create = repository.crear_notificacion

    def create_notification(
        usuario_id,
        mensaje,
        estudio_id=None,
    ):
        if usuario_id == "admin-1":
            raise ConnectionError("Could not persist the first notification.")

        return original_create(
            usuario_id=usuario_id,
            mensaje=mensaje,
            estudio_id=estudio_id,
        )

    repository.crear_notificacion = Mock(side_effect=create_notification)

    response = enviar(client)

    assert response.status_code == 201
    assert response.json()["administrativo_avisado"] is False

    assert studies.obtener(1).cobertura.demanda == PDF

    assert repository.listar_notificaciones("admin-1") == []

    assert len(repository.listar_notificaciones("admin-2")) == 1


def test_new_court_decision_after_rejection_creates_new_notifications(
    client,
    login_as,
    persistent_demand_notifications,
):
    studies, repository, _ = persistent_demand_notifications

    first = enviar(client)

    assert first.status_code == 201

    first_demand_date = studies.obtener(1).cobertura.demanda_en

    login_as(Rol.ADMINISTRATIVO_LABORATORIO)

    rejection = client.post(
        "/presupuesto_pago/estudios/1/autorizacion",
        json={
            "resultado": "Rechazado",
            "motivo": "The appeal was rejected.",
        },
    )

    assert rejection.status_code == 200

    login_as(Rol.PACIENTE, email=LUCIA)

    second = enviar(
        client,
        contenido=b"%PDF-1.4 second court decision",
    )

    assert second.status_code == 201
    assert second.json()["administrativo_avisado"] is True

    study = studies.obtener(1)

    assert study.estado == EstadoEstudio.RECHAZADO
    assert study.cobertura.demanda_en != first_demand_date

    for user_id in ("admin-1", "admin-2"):
        notifications = repository.listar_notificaciones(user_id)

        assert len(notifications) == 2

        assert notifications[0].id != notifications[1].id

        assert all(notification.estudio_id == 1 for notification in notifications)


def test_sending_the_court_decision_is_audited_without_the_file(client, entorno, audit_entries):
    audit_entries.clear()

    assert enviar(client).status_code == 201

    assert audit_entries == [
        {
            "entity": "estudio",
            "entity_id": "1",
            "action": "modificacion",
            "changed_by": "u-sesion",
            "details": {"cambio": "demanda"},
        }
    ]


def test_a_refused_court_decision_is_not_audited(client, entorno, audit_entries):
    audit_entries.clear()

    assert enviar(client, b"esto es un texto").status_code == 422

    assert audit_entries == []
