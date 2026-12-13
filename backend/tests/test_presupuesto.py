from unittest.mock import Mock

import pytest

from app.core.enums import Rol
from app.integrations.avisos import AvisosIntegracion, AvisosSimulador, obtener_avisos
from app.main import app
from app.modules.avisos.repositorio import Destinatario
from app.modules.avisos.repositorio_memoria import (
    RepositorioAvisosEnMemoria,
)
from app.modules.avisos.servicio import (
    PersistentStudyNotifications,
    ServicioAvisos,
)
from app.modules.presupuesto_pago import router as router_presupuesto
from app.modules.presupuesto_pago.repositorio import obtener_repositorio
from app.modules.presupuesto_pago.repositorio_memoria import RepositorioEstudiosEnMemoria
from app.modules.presupuesto_pago.repositorio_supabase import (
    RepositorioEstudiosSupabase,
)
from app.modules.presupuesto_pago.servicio import PresupuestoServicio


class AvisosEspia(AvisosIntegracion):
    def __init__(self):
        self.enviados: list[tuple[str, str, str]] = []

    def enviar_aviso(self, destinatario: str, canal: str, mensaje: str) -> bool:
        self.enviados.append((destinatario, canal, mensaje))
        return True


@pytest.fixture
def avisos():
    espia = AvisosEspia()
    repositorio = RepositorioEstudiosEnMemoria()
    app.dependency_overrides[obtener_repositorio] = lambda: repositorio
    app.dependency_overrides[obtener_avisos] = lambda: espia
    app.dependency_overrides[router_presupuesto.exigir_administrativo] = lambda: {"id": "u-admin"}
    yield espia
    app.dependency_overrides.clear()


def test_la_bandeja_lista_los_estudios_sin_presupuesto(client, avisos):
    r = client.get("/presupuesto_pago/estudios-pendientes")
    assert r.status_code == 200
    assert [e["id"] for e in r.json()] == [1, 2, 3]
    assert r.json()[1]["cantidad_genes"] == 8


def test_el_detalle_muestra_los_genes_y_el_importe(client, avisos):
    r = client.get("/presupuesto_pago/estudios/2")
    assert r.status_code == 200
    cuerpo = r.json()
    assert len(cuerpo["genes"]) == 8
    assert cuerpo["importe_usd"] == 590


def test_el_detalle_de_un_estudio_inexistente_da_404(client, avisos):
    assert client.get("/presupuesto_pago/estudios/99").status_code == 404


def test_emitir_publica_el_presupuesto_y_avisa_al_paciente(client, avisos):
    r = client.post("/presupuesto_pago/estudios/1/presupuesto")
    assert r.status_code == 201
    assert r.json()["importe_usd"] == 500
    assert r.json()["paciente_avisado"] is True
    assert avisos.enviados[0][0] == "lucia.fernandez@example.com"
    ids = [e["id"] for e in client.get("/presupuesto_pago/estudios-pendientes").json()]
    assert ids == [2, 3]


def test_no_se_puede_emitir_dos_veces_el_presupuesto(client, avisos):
    client.post("/presupuesto_pago/estudios/1/presupuesto")
    r = client.post("/presupuesto_pago/estudios/1/presupuesto")
    assert r.status_code == 409
    assert len(avisos.enviados) == 1


def test_el_importe_no_se_puede_editar(client, avisos):
    r = client.post("/presupuesto_pago/estudios/3/presupuesto", json={"importe_usd": 1})
    assert r.json()["importe_usd"] == 500


def test_los_endpoints_exigen_el_rol_administrativo(client, login_as):
    app.dependency_overrides[obtener_repositorio] = RepositorioEstudiosEnMemoria
    login_as(Rol.MEDICO_TRATANTE)
    assert client.get("/presupuesto_pago/estudios-pendientes").status_code == 403
    login_as(Rol.ADMINISTRATIVO_LABORATORIO)
    assert client.get("/presupuesto_pago/estudios-pendientes").status_code == 200


@pytest.fixture
def persistent_notifications():
    recipient = Destinatario(
        id="patient-1",
        email="lucia.fernandez@example.com",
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

    return repository, adapter


def test_budget_emission_creates_an_internal_notification(
    persistent_notifications,
):
    notification_repository, adapter = persistent_notifications

    study_repository = RepositorioEstudiosEnMemoria()

    service = PresupuestoServicio(
        study_repository,
        adapter,
    )

    result = service.emitir(1, "admin-1")

    notifications = notification_repository.listar_notificaciones("patient-1")

    assert result.paciente_avisado is True
    assert len(notifications) == 1
    assert notifications[0].estudio_id == 1
    assert notifications[0].usuario_id == "patient-1"
    assert notifications[0].leida is False
    assert "USD 500" in notifications[0].mensaje


def test_budget_emission_registers_the_external_delivery(
    persistent_notifications,
):
    notification_repository, adapter = persistent_notifications

    service = PresupuestoServicio(
        RepositorioEstudiosEnMemoria(),
        adapter,
    )

    service.emitir(1, "admin-1")

    delivery = notification_repository.obtener_envio_por_clave("genlab-budget-1-patient-1")

    notifications = notification_repository.listar_notificaciones("patient-1")

    assert delivery is not None
    assert delivery.notificacion_id == notifications[0].id
    assert delivery.destinatario == "lucia.fernandez@example.com"
    assert delivery.aviso_externo_id is not None
    assert delivery.estado == "pendiente"


def test_budget_remains_published_when_notification_fails():
    study_repository = RepositorioEstudiosEnMemoria()

    integration = AvisosEspia()

    integration.notify_study = Mock(
        side_effect=ConnectionError("Notification service unavailable.")
    )

    service = PresupuestoServicio(
        study_repository,
        integration,
    )

    result = service.emitir(1, "admin-1")

    assert result.paciente_avisado is False
    assert result.importe_usd == 500
    assert study_repository.obtener(1).tiene_presupuesto is True


def test_budget_notification_receives_the_correct_event_context():
    integration = AvisosEspia()
    integration.notify_study = Mock(return_value=True)

    service = PresupuestoServicio(
        RepositorioEstudiosEnMemoria(),
        integration,
    )

    service.emitir(1, "admin-1")

    integration.notify_study.assert_called_once_with(
        recipient="lucia.fernandez@example.com",
        message=(
            "Ya está disponible el presupuesto de su estudio: USD 500, "
            "con la extracción y el turno incluidos."
        ),
        study_id=1,
        event_key="budget-1",
    )


def test_budget_service_factory_uses_persistent_notifications(
    monkeypatch,
):
    study_repository = RepositorioEstudiosSupabase()
    integration = AvisosEspia()

    persistent_adapter = Mock(
        spec=PersistentStudyNotifications,
    )

    factory = Mock(
        return_value=persistent_adapter,
    )

    monkeypatch.setattr(
        router_presupuesto,
        "build_study_notifications",
        factory,
    )

    service = router_presupuesto.obtener_servicio(
        study_repository,
        integration,
    )

    factory.assert_called_once_with(integration)

    assert service.repositorio is study_repository
    assert service.avisos is persistent_adapter


def test_budget_service_factory_preserves_injected_test_notifications(
    monkeypatch,
):
    study_repository = RepositorioEstudiosEnMemoria()
    integration = AvisosEspia()

    factory = Mock()

    monkeypatch.setattr(
        router_presupuesto,
        "build_study_notifications",
        factory,
    )

    service = router_presupuesto.obtener_servicio(
        study_repository,
        integration,
    )

    factory.assert_not_called()

    assert service.repositorio is study_repository
    assert service.avisos is integration


def test_emitting_the_budget_is_audited_with_the_amount(client, avisos, audit_entries):
    assert client.post("/presupuesto_pago/estudios/1/presupuesto").status_code == 201

    assert audit_entries == [
        {
            "entity": "estudio",
            "entity_id": "1",
            "action": "alta",
            "changed_by": "u-admin",
            "details": {"cambio": "presupuesto", "importe_usd": 500},
        }
    ]


def test_a_failing_audit_does_not_undo_the_budget(client, avisos, monkeypatch):
    def broken(row):
        raise RuntimeError("the audit table is down")

    monkeypatch.setattr("app.modules.auditoria.repository.insert", broken)

    r = client.post("/presupuesto_pago/estudios/1/presupuesto")

    assert r.status_code == 201
    assert r.json()["importe_usd"] == 500
