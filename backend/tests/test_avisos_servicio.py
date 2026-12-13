from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from app.core.enums import Rol
from app.integrations.avisos import (
    AvisosError,
    AvisosSimulador,
)
from app.modules.avisos.repositorio import (
    ConflictoIdempotencia,
    Destinatario,
)
from app.modules.avisos.repositorio_memoria import (
    RepositorioAvisosEnMemoria,
)
from app.modules.avisos.servicio import (
    ServicioAvisos,
)

PACIENTE_ID = "paciente-1"
OTRO_PACIENTE_ID = "paciente-2"
ADMIN_ID = "admin-1"


@pytest.fixture
def repositorio():

    usuarios = [
        Destinatario(
            id=PACIENTE_ID,
            email="paciente@example.com",
            rol=Rol.PACIENTE,
            bloqueado=False,
        ),
        Destinatario(
            id=OTRO_PACIENTE_ID,
            email="otro@example.com",
            rol=Rol.PACIENTE,
            bloqueado=False,
        ),
        Destinatario(
            id=ADMIN_ID,
            email="admin@example.com",
            rol=Rol.ADMINISTRATIVO_LABORATORIO,
            bloqueado=False,
        ),
        Destinatario(
            id="admin-bloqueado",
            email="bloqueado@example.com",
            rol=Rol.ADMINISTRATIVO_LABORATORIO,
            bloqueado=True,
        ),
    ]

    return RepositorioAvisosEnMemoria(usuarios=usuarios)


@pytest.fixture
def integracion():
    return AvisosSimulador()


@pytest.fixture
def servicio(repositorio, integracion):
    return ServicioAvisos(
        repositorio=repositorio,
        integracion=integracion,
    )


def enviar(servicio, clave="resultado-123"):

    return servicio.enviar_correo(
        destinatario="paciente@example.com",
        asunto="Resultado disponible",
        mensaje="Consultá tu estudio en GenLab.",
        clave_idempotencia=clave,
        referencia="ESTUDIO-123",
    )


# ============================================================
# NOTIFICACIONES INTERNAS
# ============================================================


def test_crear_notificacion(servicio):

    aviso = servicio.crear_notificacion(
        usuario_id=PACIENTE_ID,
        mensaje="Resultado disponible",
        estudio_id=123,
    )

    assert aviso.usuario_id == PACIENTE_ID
    assert aviso.estudio_id == 123
    assert aviso.mensaje == "Resultado disponible"
    assert aviso.leida is False


def test_notificacion_usuario_inexistente(servicio):

    with pytest.raises(LookupError):
        servicio.crear_notificacion(
            usuario_id="inexistente",
            mensaje="Mensaje",
        )


def test_notificacion_mensaje_vacio(servicio):

    with pytest.raises(ValueError):
        servicio.crear_notificacion(
            usuario_id=PACIENTE_ID,
            mensaje="   ",
        )


def test_listar_notificaciones_propias(servicio):

    servicio.crear_notificacion(
        PACIENTE_ID,
        "Aviso propio",
    )

    servicio.crear_notificacion(
        OTRO_PACIENTE_ID,
        "Aviso ajeno",
    )

    avisos = servicio.listar_notificaciones(PACIENTE_ID)

    assert len(avisos) == 1
    assert avisos[0].mensaje == "Aviso propio"


def test_listar_notificaciones_vacias(servicio):

    assert servicio.listar_notificaciones(PACIENTE_ID) == []


def test_obtener_notificacion_propia(servicio):

    aviso = servicio.crear_notificacion(
        PACIENTE_ID,
        "Aviso propio",
    )

    resultado = servicio.obtener_notificacion(
        aviso.id,
        PACIENTE_ID,
    )

    assert resultado == aviso


def test_no_permite_consultar_notificacion_ajena(
    servicio,
):

    aviso = servicio.crear_notificacion(
        PACIENTE_ID,
        "Aviso privado",
    )

    resultado = servicio.obtener_notificacion(
        aviso.id,
        OTRO_PACIENTE_ID,
    )

    assert resultado is None


def test_contar_pendientes(servicio):

    servicio.crear_notificacion(
        PACIENTE_ID,
        "Primer aviso",
    )

    servicio.crear_notificacion(
        PACIENTE_ID,
        "Segundo aviso",
    )

    servicio.crear_notificacion(
        OTRO_PACIENTE_ID,
        "Aviso ajeno",
    )

    assert servicio.contar_pendientes(PACIENTE_ID) == 2


def test_contar_pendientes_sin_avisos(servicio):

    assert servicio.contar_pendientes(PACIENTE_ID) == 0


def test_paginacion(servicio):

    for numero in range(5):
        servicio.crear_notificacion(
            PACIENTE_ID,
            f"Aviso {numero}",
        )

    primera = servicio.listar_notificaciones(
        PACIENTE_ID,
        limite=2,
    )

    segunda = servicio.listar_notificaciones(
        PACIENTE_ID,
        limite=2,
        desplazamiento=2,
    )

    assert len(primera) == 2
    assert len(segunda) == 2

    assert {aviso.id for aviso in primera}.isdisjoint({aviso.id for aviso in segunda})


@pytest.mark.parametrize(
    "limite, desplazamiento",
    [
        (0, 0),
        (101, 0),
        (10, -1),
    ],
)
def test_paginacion_invalida(
    servicio,
    limite,
    desplazamiento,
):

    with pytest.raises(ValueError):
        servicio.listar_notificaciones(
            PACIENTE_ID,
            limite=limite,
            desplazamiento=desplazamiento,
        )


# ============================================================
# DESTINATARIOS
# ============================================================


def test_obtener_destinatario(servicio):

    usuario = servicio.obtener_destinatario(PACIENTE_ID)

    assert usuario.email == "paciente@example.com"


def test_destinatario_inexistente(servicio):

    with pytest.raises(LookupError):
        servicio.obtener_destinatario("inexistente")


def test_obtener_destinatario_por_email(servicio):

    usuario = servicio.obtener_destinatario_por_email("paciente@example.com")

    assert usuario.id == PACIENTE_ID


def test_listar_destinatarios_por_rol(servicio):

    usuarios = servicio.listar_destinatarios_por_rol(Rol.ADMINISTRATIVO_LABORATORIO)

    assert len(usuarios) == 1
    assert usuarios[0].id == ADMIN_ID


# ============================================================
# ENVÍOS EXTERNOS
# ============================================================


def test_enviar_correo(servicio, repositorio):

    envio = enviar(servicio)

    assert envio.estado == "pendiente"
    assert envio.aviso_externo_id is not None

    persistido = repositorio.obtener_envio(envio.id)

    assert persistido == envio


def test_correo_no_crea_notificacion_automatica(
    servicio,
):

    enviar(servicio)

    assert servicio.contar_pendientes(PACIENTE_ID) == 0


def test_correo_asociado_a_notificacion(
    servicio,
):

    aviso = servicio.crear_notificacion(
        PACIENTE_ID,
        "Resultado disponible",
        estudio_id=123,
    )

    envio = servicio.enviar_correo(
        destinatario="paciente@example.com",
        asunto="Resultado disponible",
        mensaje="Consultá GenLab.",
        clave_idempotencia="resultado-123",
        notificacion_id=aviso.id,
    )

    assert envio.notificacion_id == aviso.id


def test_registra_envio_antes_de_llamar_ma7(
    servicio,
    repositorio,
    integracion,
    monkeypatch,
):

    crear_original = integracion.crear_aviso

    def verificar(*args, **kwargs):

        registrado = repositorio.obtener_envio_por_clave(kwargs["clave_idempotencia"])

        assert registrado is not None
        assert registrado.estado == "registrado"

        return crear_original(*args, **kwargs)

    monkeypatch.setattr(
        integracion,
        "crear_aviso",
        verificar,
    )

    enviar(servicio)


def test_envio_idempotente(
    servicio,
    repositorio,
    integracion,
    monkeypatch,
):

    primero = enviar(servicio)

    def no_enviar(*args, **kwargs):
        pytest.fail("No debe volver a invocarse MA7.")

    monkeypatch.setattr(
        integracion,
        "crear_aviso",
        no_enviar,
    )

    segundo = enviar(servicio)

    assert primero.id == segundo.id
    assert len(repositorio.envios) == 1


def test_conflicto_de_idempotencia(servicio):

    enviar(servicio)

    with pytest.raises(ConflictoIdempotencia):
        servicio.enviar_correo(
            destinatario="otro@example.com",
            asunto="Resultado disponible",
            mensaje="Consultá GenLab.",
            clave_idempotencia="resultado-123",
        )


def test_destinatario_invalido_no_registra_envio(
    servicio,
    repositorio,
):

    with pytest.raises(ValueError):
        servicio.enviar_correo(
            destinatario="correo-invalido",
            asunto="Asunto",
            mensaje="Mensaje",
            clave_idempotencia="evento-1",
        )

    assert len(repositorio.envios) == 0


def test_envio_rechazado(
    servicio,
    integracion,
    monkeypatch,
):

    def rechazar(*args, **kwargs):

        raise AvisosError(
            status_externo=400,
        )

    monkeypatch.setattr(
        integracion,
        "crear_aviso",
        rechazar,
    )

    envio = enviar(servicio)

    assert envio.estado == "rechazado"
    assert envio.codigo_http == 400
    assert envio.aviso_externo_id is None


def test_envio_incierto(
    servicio,
    integracion,
    monkeypatch,
):

    def fallar(*args, **kwargs):

        raise AvisosError(
            resultado_incierto=True,
        )

    monkeypatch.setattr(
        integracion,
        "crear_aviso",
        fallar,
    )

    envio = enviar(servicio)

    assert envio.estado == "incierto"
    assert envio.aviso_externo_id is None


def test_reintento_envio_incierto(
    servicio,
    integracion,
    monkeypatch,
):

    crear_original = integracion.crear_aviso

    def fallar(*args, **kwargs):

        raise AvisosError(
            resultado_incierto=True,
        )

    monkeypatch.setattr(
        integracion,
        "crear_aviso",
        fallar,
    )

    primero = enviar(servicio)

    monkeypatch.setattr(
        integracion,
        "crear_aviso",
        crear_original,
    )

    segundo = enviar(servicio)

    assert primero.id == segundo.id
    assert segundo.estado == "pendiente"

    assert primero.clave_idempotencia == segundo.clave_idempotencia


# ============================================================
# SEGUIMIENTO
# ============================================================


def habilitar_consulta(repositorio, envio):

    repositorio.envios[envio.id] = replace(
        envio,
        consultado_en=(datetime.now(UTC) - timedelta(minutes=2)),
    )


def test_consultar_envio_inexistente(servicio):

    with pytest.raises(LookupError):
        servicio.consultar_estado_envio("inexistente")


def test_no_consultar_antes_de_un_minuto(
    servicio,
    integracion,
    monkeypatch,
):

    envio = enviar(servicio)

    def no_consultar(*args, **kwargs):
        pytest.fail("Todavía no transcurrió un minuto.")

    monkeypatch.setattr(
        integracion,
        "consultar_aviso",
        no_consultar,
    )

    resultado = servicio.consultar_estado_envio(envio.id)

    assert resultado == envio


@pytest.mark.parametrize(
    "estado",
    ["pendiente", "enviado", "parcial", "fallido"],
)
def test_actualizar_estado_externo(
    servicio,
    repositorio,
    integracion,
    monkeypatch,
    estado,
):

    envio = enviar(servicio)

    habilitar_consulta(
        repositorio,
        envio,
    )

    monkeypatch.setattr(
        integracion,
        "consultar_aviso",
        lambda aviso_id: {
            "id": aviso_id,
            "estado": estado,
        },
    )

    resultado = servicio.consultar_estado_envio(envio.id)

    assert resultado.estado == estado

    assert resultado.aviso_externo_id == envio.aviso_externo_id


def test_error_consulta_conserva_estado(
    servicio,
    repositorio,
    integracion,
    monkeypatch,
):

    envio = enviar(servicio)

    habilitar_consulta(
        repositorio,
        envio,
    )

    def fallar(*args, **kwargs):

        raise AvisosError(
            status_externo=500,
        )

    monkeypatch.setattr(
        integracion,
        "consultar_aviso",
        fallar,
    )

    resultado = servicio.consultar_estado_envio(envio.id)

    assert resultado.estado == "pendiente"
    assert resultado.codigo_http == 500


def test_no_consultar_envio_finalizado(
    servicio,
    repositorio,
    integracion,
    monkeypatch,
):

    envio = enviar(servicio)

    repositorio.actualizar_envio(
        envio_id=envio.id,
        estado="enviado",
    )

    def no_consultar(*args, **kwargs):
        pytest.fail("El envío ya está finalizado.")

    monkeypatch.setattr(
        integracion,
        "consultar_aviso",
        no_consultar,
    )

    resultado = servicio.consultar_estado_envio(envio.id)

    assert resultado.estado == "enviado"


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        ("pendiente", True),
        ("enviado", True),
        ("rechazado", False),
        ("incierto", False),
        ("fallido", False),
        ("parcial", False),
    ],
)
def test_account_credentials_delivery_status(
    monkeypatch,
    status,
    expected,
):
    from types import SimpleNamespace
    from unittest.mock import Mock

    from app.modules.avisos import servicio

    fake_service = Mock()
    fake_service.enviar_correo.return_value = SimpleNamespace(
        estado=status,
    )

    monkeypatch.setattr(
        servicio,
        "obtener_servicio",
        lambda: fake_service,
    )

    result = servicio.send_account_credentials(
        user_id="test-user-1",
        email="user@example.com",
        message="Temporary credentials for testing.",
    )

    assert result is expected

    fake_service.enviar_correo.assert_called_once_with(
        destinatario="user@example.com",
        asunto="Credenciales de acceso a GenLab",
        mensaje="Temporary credentials for testing.",
        clave_idempotencia="genlab-account-credentials-test-user-1",
        referencia="ACCOUNT-test-user-1",
    )

    fake_service.crear_notificacion.assert_not_called()


def test_account_credentials_use_a_stable_idempotency_key(
    monkeypatch,
):
    from types import SimpleNamespace
    from unittest.mock import Mock

    from app.modules.avisos import servicio

    fake_service = Mock()
    fake_service.enviar_correo.return_value = SimpleNamespace(
        estado="pendiente",
    )

    monkeypatch.setattr(
        servicio,
        "obtener_servicio",
        lambda: fake_service,
    )

    for _ in range(2):
        servicio.send_account_credentials(
            user_id="test-user-1",
            email="user@example.com",
            message="Temporary credentials for testing.",
        )

    calls = fake_service.enviar_correo.call_args_list

    assert len(calls) == 2
    assert calls[0].kwargs == calls[1].kwargs


def test_account_credentials_propagate_unexpected_errors(
    monkeypatch,
):
    from unittest.mock import Mock

    from app.modules.avisos import servicio

    fake_service = Mock()
    fake_service.enviar_correo.side_effect = ConnectionError(
        "Service unavailable",
    )

    monkeypatch.setattr(
        servicio,
        "obtener_servicio",
        lambda: fake_service,
    )

    with pytest.raises(ConnectionError):
        servicio.send_account_credentials(
            user_id="test-user-1",
            email="user@example.com",
            message="Temporary credentials for testing.",
        )


def test_notify_role_with_event_key_does_not_repeat_the_notice(servicio, repositorio):
    kwargs = {
        "role": Rol.ADMINISTRATIVO_LABORATORIO.value,
        "message": "Lote urgente",
        "study_id": 7,
        "event_key": "urgent-batch-closed-3",
    }

    assert servicio.notify_role(**kwargs) is True
    assert servicio.notify_role(**kwargs) is True

    # Only the active administrator is notified, and only once for the event.
    assert len(servicio.listar_notificaciones(ADMIN_ID)) == 1
