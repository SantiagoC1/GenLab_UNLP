from datetime import UTC, datetime
from unittest.mock import Mock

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
from tests.fakes import AvisosCaido, AvisosEspia, ObrasSocialesFalsa

LUCIA = "lucia.fernandez@example.com"


@pytest.fixture
def entorno(client, login_as):
    """Lucía chose OSDE (pending); Martín has a budget but no coverage."""
    repositorio = RepositorioEstudiosEnMemoria()
    avisos = AvisosEspia()
    app.dependency_overrides[obtener_repositorio] = lambda: repositorio
    app.dependency_overrides[obtener_avisos] = lambda: avisos
    app.dependency_overrides[obtener_obras_sociales] = ObrasSocialesFalsa
    for estudio_id, importe in ((1, 500), (2, 590)):
        repositorio.guardar_presupuesto(estudio_id, importe, datetime.now(UTC))
    login_as(Rol.PACIENTE, email=LUCIA)
    client.post("/presupuesto_pago/mis-estudios/1/cobertura", json={"obra_social": "OSDE"})
    login_as(Rol.ADMINISTRATIVO_LABORATORIO)
    return repositorio, avisos


def responder(client, resultado, motivo=None, estudio=1):
    cuerpo = {"resultado": resultado} | ({"motivo": motivo} if motivo else {})
    return client.post(f"/presupuesto_pago/estudios/{estudio}/autorizacion", json=cuerpo)


def test_la_bandeja_lista_los_estudios_con_la_autorizacion_pendiente(client, entorno):
    r = client.get("/presupuesto_pago/autorizaciones-pendientes")
    assert r.status_code == 200
    assert r.json() == [
        {
            "estudio_id": 1,
            "paciente": "Lucía Fernández",
            "obra_social": "OSDE",
            "porcentaje": 80,
            "importe_usd": 500,
            "estado_estudio": "Creado",
            "motivo_rechazo": None,
            "con_demanda": False,
            "demanda_nombre": None,
        }
    ]


def test_autorizar_pasa_el_estudio_a_autorizado_asienta_la_operacion_y_avisa(client, entorno):
    repositorio, avisos = entorno
    r = responder(client, "Autorizado")
    assert r.status_code == 200
    assert r.json()["estado"] == "Autorizado"
    assert r.json()["paciente_avisado"] is True
    estudio = repositorio.obtener(1)
    assert estudio.estado == EstadoEstudio.AUTORIZADO
    assert estudio.cobertura.estado == "Autorizado"
    assert estudio.cobertura.resuelta_en is not None

    (asiento,) = repositorio.asientos
    assert (asiento.estudio_id, asiento.importe_usd) == (1, 500)
    assert "OSDE" in asiento.metodo
    assert "turno" in avisos.para(LUCIA)[0]
    assert client.get("/presupuesto_pago/autorizaciones-pendientes").json() == []


def test_rechazar_guarda_el_motivo_pasa_a_rechazado_y_avisa(client, entorno):
    repositorio, avisos = entorno
    r = responder(client, "Rechazado", "El estudio no está en el nomenclador.")
    assert r.status_code == 200
    assert r.json()["estado"] == "Rechazado"
    assert r.json()["motivo"] == "El estudio no está en el nomenclador."
    estudio = repositorio.obtener(1)
    assert estudio.estado == EstadoEstudio.RECHAZADO
    assert estudio.cobertura.motivo_rechazo == "El estudio no está en el nomenclador."
    assert "nomenclador" in avisos.para(LUCIA)[0]
    assert repositorio.asientos == []


def test_el_rechazo_exige_el_motivo(client, entorno):
    assert responder(client, "Rechazado").status_code == 422
    assert responder(client, "Rechazado", "   ").status_code == 422
    assert entorno[0].obtener(1).estado == EstadoEstudio.CREADO


def test_la_respuesta_tiene_que_ser_autorizado_o_rechazado(client, entorno):
    assert responder(client, "Pendiente").status_code == 422


def test_el_estudio_no_avanza_hasta_que_se_registra_la_respuesta(client, entorno):
    repositorio, _ = entorno
    assert repositorio.obtener(1).estado == EstadoEstudio.CREADO
    assert repositorio.obtener(1).cobertura.estado == "Pendiente"


def test_no_se_responde_dos_veces_ni_sin_cobertura(client, entorno):
    responder(client, "Autorizado")
    assert responder(client, "Autorizado").status_code == 409
    assert responder(client, "Rechazado", "otro").status_code == 409
    sin_cobertura = responder(client, "Autorizado", estudio=2)
    assert sin_cobertura.status_code == 409
    assert sin_cobertura.json()["code"] == "sin_autorizacion_pendiente"
    assert responder(client, "Autorizado", estudio=99).status_code == 404


def test_un_estudio_autorizado_ya_no_admite_el_pago_particular(client, entorno, login_as):
    responder(client, "Autorizado")
    login_as(Rol.PACIENTE, email=LUCIA)
    r = client.post("/presupuesto_pago/mis-estudios/1/pago", json={"metodo": "transferencia"})
    assert r.status_code == 409
    assert "Autorizado" in r.json()["detalle"]


def test_el_paciente_ve_el_motivo_del_rechazo(client, entorno, login_as):
    responder(client, "Rechazado", "Sin cobertura para estudios genéticos.")
    login_as(Rol.PACIENTE, email=LUCIA)
    cobertura = client.get("/presupuesto_pago/mis-estudios").json()[0]["cobertura"]
    assert cobertura["estado"] == "Rechazado"
    assert cobertura["motivo_rechazo"] == "Sin cobertura para estudios genéticos."


def test_si_el_aviso_falla_la_respuesta_igual_queda_registrada(client, entorno):
    app.dependency_overrides[obtener_avisos] = AvisosCaido
    r = responder(client, "Autorizado")
    assert r.status_code == 200
    assert r.json()["paciente_avisado"] is False
    assert entorno[0].obtener(1).estado == EstadoEstudio.AUTORIZADO


def test_solo_el_administrativo_registra_la_respuesta(client, entorno, login_as):
    login_as(Rol.PACIENTE, email=LUCIA)
    assert responder(client, "Autorizado").status_code == 403
    assert client.get("/presupuesto_pago/autorizaciones-pendientes").status_code == 403
    assert entorno[0].obtener(1).estado == EstadoEstudio.CREADO


# --- Persistent study notifications -----------------------------------------


@pytest.fixture
def persistent_authorization_notifications(entorno):
    studies, _ = entorno

    recipient = Destinatario(
        id="patient-1",
        email=LUCIA,
        rol=Rol.PACIENTE,
        bloqueado=False,
    )

    repository = RepositorioAvisosEnMemoria(
        usuarios=[recipient],
    )

    integration = AvisosSimulador()

    service = ServicioAvisos(
        repositorio=repository,
        integracion=integration,
    )

    adapter = PersistentStudyNotifications(service)

    app.dependency_overrides[obtener_avisos] = lambda: adapter

    return studies, repository, integration


def test_approved_coverage_creates_persistent_notifications(
    client,
    persistent_authorization_notifications,
):
    studies, repository, _ = persistent_authorization_notifications

    response = responder(client, "Autorizado")

    assert response.status_code == 200
    assert response.json()["paciente_avisado"] is True

    study = studies.obtener(1)

    assert study.estado == EstadoEstudio.AUTORIZADO
    assert len(studies.asientos) == 1

    notifications = repository.listar_notificaciones("patient-1")

    assert len(notifications) == 1

    notification = notifications[0]

    assert notification.usuario_id == "patient-1"
    assert notification.estudio_id == 1
    assert notification.leida is False
    assert "autorizó" in notification.mensaje
    assert "turno" in notification.mensaje

    resolved_at = study.cobertura.resuelta_en.isoformat()

    delivery = repository.obtener_envio_por_clave(f"genlab-authorization-1-{resolved_at}-patient-1")

    assert delivery is not None
    assert delivery.notificacion_id == notification.id
    assert delivery.destinatario == LUCIA
    assert delivery.aviso_externo_id is not None
    assert delivery.estado == "pendiente"


def test_rejected_coverage_creates_persistent_notifications(
    client,
    persistent_authorization_notifications,
):
    studies, repository, _ = persistent_authorization_notifications

    reason = "The study is not covered."

    response = responder(
        client,
        "Rechazado",
        reason,
    )

    assert response.status_code == 200
    assert response.json()["paciente_avisado"] is True

    study = studies.obtener(1)

    assert study.estado == EstadoEstudio.RECHAZADO
    assert study.cobertura.motivo_rechazo == reason
    assert studies.asientos == []

    notifications = repository.listar_notificaciones("patient-1")

    assert len(notifications) == 1

    notification = notifications[0]

    assert notification.estudio_id == 1
    assert notification.leida is False
    assert "rechazó" in notification.mensaje
    assert reason in notification.mensaje
    assert "reautorización" in notification.mensaje

    resolved_at = study.cobertura.resuelta_en.isoformat()

    delivery = repository.obtener_envio_por_clave(f"genlab-authorization-1-{resolved_at}-patient-1")

    assert delivery is not None
    assert delivery.notificacion_id == notification.id
    assert delivery.estado == "pendiente"


@pytest.mark.parametrize(
    "result,reason",
    [
        ("Autorizado", None),
        ("Rechazado", "Coverage rejected."),
    ],
)
def test_repeated_coverage_resolution_does_not_duplicate_notifications(
    client,
    persistent_authorization_notifications,
    result,
    reason,
):
    _, repository, integration = persistent_authorization_notifications

    integration.crear_aviso = Mock(wraps=integration.crear_aviso)

    first = responder(client, result, reason)
    second = responder(client, result, reason)

    assert first.status_code == 200
    assert second.status_code == 409

    assert len(repository.listar_notificaciones("patient-1")) == 1
    assert len(repository.envios) == 1

    integration.crear_aviso.assert_called_once()


def test_pending_coverage_creates_no_notifications(
    client,
    persistent_authorization_notifications,
):
    studies, repository, integration = persistent_authorization_notifications

    integration.crear_aviso = Mock(wraps=integration.crear_aviso)

    response = client.get("/presupuesto_pago/autorizaciones-pendientes")

    assert response.status_code == 200
    assert studies.obtener(1).estado == EstadoEstudio.CREADO

    assert repository.listar_notificaciones("patient-1") == []
    assert repository.envios == {}

    integration.crear_aviso.assert_not_called()


def test_rejection_without_reason_creates_no_notifications(
    client,
    persistent_authorization_notifications,
):
    studies, repository, integration = persistent_authorization_notifications

    integration.crear_aviso = Mock(wraps=integration.crear_aviso)

    response = responder(client, "Rechazado")

    assert response.status_code == 422
    assert studies.obtener(1).estado == EstadoEstudio.CREADO

    assert repository.listar_notificaciones("patient-1") == []
    assert repository.envios == {}

    integration.crear_aviso.assert_not_called()


@pytest.mark.parametrize(
    "result,reason,expected_state",
    [
        ("Autorizado", None, EstadoEstudio.AUTORIZADO),
        (
            "Rechazado",
            "Coverage rejected.",
            EstadoEstudio.RECHAZADO,
        ),
    ],
)
def test_coverage_resolution_survives_external_notification_failure(
    client,
    persistent_authorization_notifications,
    result,
    reason,
    expected_state,
):
    studies, repository, integration = persistent_authorization_notifications

    integration.crear_aviso = Mock(
        side_effect=ConnectionError("External notification service unavailable.")
    )

    response = responder(client, result, reason)

    assert response.status_code == 200
    assert response.json()["paciente_avisado"] is False

    assert studies.obtener(1).estado == expected_state

    notifications = repository.listar_notificaciones("patient-1")

    assert len(notifications) == 1
    assert notifications[0].estudio_id == 1

    if result == "Autorizado":
        assert len(studies.asientos) == 1
    else:
        assert studies.asientos == []

    integration.crear_aviso.assert_called_once()


def test_unauthorized_user_creates_no_coverage_notifications(
    client,
    login_as,
    persistent_authorization_notifications,
):
    studies, repository, integration = persistent_authorization_notifications

    integration.crear_aviso = Mock(wraps=integration.crear_aviso)

    login_as(Rol.PACIENTE, email=LUCIA)

    response = responder(client, "Autorizado")

    assert response.status_code == 403
    assert studies.obtener(1).estado == EstadoEstudio.CREADO

    assert repository.listar_notificaciones("patient-1") == []
    assert repository.envios == {}

    integration.crear_aviso.assert_not_called()


def test_coverage_resolution_without_pending_request_creates_no_notifications(
    client,
    persistent_authorization_notifications,
):
    _, repository, integration = persistent_authorization_notifications

    integration.crear_aviso = Mock(wraps=integration.crear_aviso)

    response = responder(
        client,
        "Autorizado",
        estudio=2,
    )

    assert response.status_code == 409

    assert repository.listar_notificaciones("patient-1") == []
    assert repository.envios == {}

    integration.crear_aviso.assert_not_called()


def test_successive_coverage_resolutions_create_distinct_notifications(
    client,
    login_as,
    persistent_authorization_notifications,
):
    studies, repository, integration = persistent_authorization_notifications

    integration.crear_aviso = Mock(wraps=integration.crear_aviso)

    first = responder(
        client,
        "Rechazado",
        "Initial rejection.",
    )

    assert first.status_code == 200
    assert first.json()["paciente_avisado"] is True

    first_resolution = studies.obtener(1).cobertura.resuelta_en

    login_as(Rol.PACIENTE, email=LUCIA)

    demand = client.post(
        "/presupuesto_pago/mis-estudios/1/demanda",
        content=b"%PDF-1.4 example court decision",
        headers={"Content-Type": "application/pdf"},
    )

    assert demand.status_code == 201

    login_as(Rol.ADMINISTRATIVO_LABORATORIO)

    second = responder(
        client,
        "Rechazado",
        "Second rejection.",
    )

    assert second.status_code == 200
    assert second.json()["paciente_avisado"] is True

    second_resolution = studies.obtener(1).cobertura.resuelta_en

    assert first_resolution != second_resolution

    login_as(Rol.PACIENTE, email=LUCIA)

    demand = client.post(
        "/presupuesto_pago/mis-estudios/1/demanda",
        content=b"%PDF-1.4 second court decision",
        headers={"Content-Type": "application/pdf"},
    )

    assert demand.status_code == 201

    login_as(Rol.ADMINISTRATIVO_LABORATORIO)

    third = responder(client, "Autorizado")

    assert third.status_code == 200
    assert third.json()["paciente_avisado"] is True

    study = studies.obtener(1)

    assert study.estado == EstadoEstudio.AUTORIZADO
    assert len(studies.asientos) == 1

    notifications = repository.listar_notificaciones("patient-1")

    assert len(notifications) == 3
    assert len(repository.envios) == 3

    resolution_dates = [
        first_resolution,
        second_resolution,
        study.cobertura.resuelta_en,
    ]

    for resolved_at in resolution_dates:
        delivery = repository.obtener_envio_por_clave(
            f"genlab-authorization-1-{resolved_at.isoformat()}-patient-1"
        )

        assert delivery is not None
        assert delivery.estado == "pendiente"

    messages = [notice.mensaje for notice in notifications]

    assert any("Initial rejection." in message for message in messages)
    assert any("Second rejection." in message for message in messages)
    assert any("autorizó" in message for message in messages)

    assert integration.crear_aviso.call_count == 3


def test_the_answer_of_the_obra_social_is_audited_without_the_reason(
    client, entorno, audit_entries
):
    audit_entries.clear()

    responder(client, "Rechazado", "No cubre estudios genéticos.")

    assert audit_entries == [
        {
            "entity": "estudio",
            "entity_id": "1",
            "action": "autorizacion",
            "changed_by": "u-sesion",
            "details": {"cambio": "autorizacion", "resultado": "Rechazado"},
        }
    ]


def test_an_authorization_is_audited_with_its_percentage(client, entorno, audit_entries):
    audit_entries.clear()

    responder(client, "Autorizado")

    (entrada,) = audit_entries
    assert entrada["action"] == "autorizacion"
    assert entrada["details"] == {
        "cambio": "autorizacion",
        "resultado": "Autorizado",
        "porcentaje": 80,
    }
