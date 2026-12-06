"""M6-RF4: the dispatcher that sends the appointment reminders that are due."""

from datetime import datetime, timedelta

import pytest

from app.core.config import get_settings
from app.core.enums import EstadoEstudio, Rol
from app.integrations.avisos import AvisosIntegracion, obtener_avisos
from app.main import app
from app.modules.presupuesto_pago.repositorio import obtener_repositorio
from app.modules.presupuesto_pago.repositorio_memoria import RepositorioEstudiosEnMemoria
from app.modules.turnos import reglas
from app.modules.turnos.reglas import ARG
from app.modules.turnos.repositorio import obtener_repositorio as obtener_repositorio_turnos
from app.modules.turnos.repositorio_memoria import RepositorioTurnosEnMemoria
from tests.fakes import AvisosEspia

LUCIA = "lucia.fernandez@example.com"
MARTIN = "martin.gomez@example.com"
AHORA = datetime(2026, 11, 2, 10, 7, tzinfo=ARG)
CERCA = datetime(2026, 11, 3, 9, 15, tzinfo=ARG)  # its reminder time (the day before) has passed
LEJOS = datetime(2026, 11, 9, 9, 15, tzinfo=ARG)  # its reminder is due on 2026-11-08
URL = "/turnos/recordatorios/enviar"
SECRETO = "secreto-de-prueba"
CABECERA = {"X-Scheduler-Secret": SECRETO}


class AvisosQueFallaUnaVez(AvisosIntegracion):
    def __init__(self):
        self.falla = True
        self.enviados: list[tuple[str, str, str]] = []

    def enviar_aviso(self, destinatario: str, canal: str, mensaje: str) -> bool:
        if self.falla:
            raise ConnectionError("sin servicio")
        self.enviados.append((destinatario, canal, mensaje))
        return True


@pytest.fixture
def entorno(client, login_as, monkeypatch):
    """Lucía's appointment (turno 1) is near; Martín's (turno 2) is a week away."""
    monkeypatch.setattr(get_settings(), "recordatorios_secret", SECRETO)
    estudios = RepositorioEstudiosEnMemoria()
    turnos = RepositorioTurnosEnMemoria()
    avisos = AvisosEspia()
    reloj = {"ahora": AHORA, "avisos": avisos}
    estudios.cambiar_estado(1, EstadoEstudio.PAGADO, AHORA)
    estudios.cambiar_estado(2, EstadoEstudio.AUTORIZADO, AHORA)
    app.dependency_overrides[obtener_repositorio] = lambda: estudios
    app.dependency_overrides[obtener_repositorio_turnos] = lambda: turnos
    app.dependency_overrides[obtener_avisos] = lambda: reloj["avisos"]
    app.dependency_overrides[reglas.ahora] = lambda: reloj["ahora"]
    for contacto, estudio_id, inicio in ((LUCIA, 1, CERCA), (MARTIN, 2, LEJOS)):
        login_as(Rol.PACIENTE, email=contacto)
        r = client.post(
            "/turnos/reservas",
            json={"estudio_id": estudio_id, "laboratorio_id": 1, "inicio": inicio.isoformat()},
        )
        assert r.status_code == 201
    avisos.enviados.clear()  # the booking notices are not what is under test
    return turnos, reloj


def correr(client):
    r = client.post(URL, headers=CABECERA)
    assert r.status_code == 200
    return r.json()


def test_envia_el_recordatorio_vencido_al_paciente(client, entorno):
    turnos, reloj = entorno
    resumen = correr(client)
    assert resumen == {"enviados": 1, "fallidos": 0, "claves": ["reminder-1"]}
    avisos = reloj["avisos"]
    assert [d for d, _, _ in avisos.enviados] == [LUCIA]
    assert avisos.enviados[0][1] == "email"
    assert "Laboratorio de extracción" in avisos.enviados[0][2]
    assert "03/11/2026 a las 09:15" in avisos.enviados[0][2]
    assert turnos.obtener_turno(1).recordatorio.enviado_en == AHORA


def test_un_recordatorio_que_todavia_no_vence_no_sale(client, entorno):
    turnos, reloj = entorno
    correr(client)
    assert reloj["avisos"].para(MARTIN) == []
    assert turnos.obtener_turno(2).recordatorio.enviado_en is None


def test_cuando_llega_su_hora_sale(client, entorno):
    _, reloj = entorno
    correr(client)
    reloj["ahora"] = LEJOS - timedelta(hours=24)
    assert correr(client) == {"enviados": 1, "fallidos": 0, "claves": ["reminder-2"]}
    assert len(reloj["avisos"].para(MARTIN)) == 1


def test_un_turno_cancelado_no_recibe_recordatorio(client, login_as, entorno):
    _, reloj = entorno
    login_as(Rol.PACIENTE, email=LUCIA)
    assert client.post("/turnos/1/cancelar").status_code == 200
    reloj["avisos"].enviados.clear()
    assert correr(client) == {"enviados": 0, "fallidos": 0, "claves": []}
    assert reloj["avisos"].enviados == []


def test_un_recordatorio_ya_enviado_no_se_repite(client, entorno):
    _, reloj = entorno
    assert correr(client)["enviados"] == 1
    assert correr(client) == {"enviados": 0, "fallidos": 0, "claves": []}
    assert len(reloj["avisos"].enviados) == 1


def test_un_turno_que_ya_empezo_no_recibe_recordatorio(client, entorno):
    _, reloj = entorno
    reloj["ahora"] = CERCA + timedelta(minutes=1)
    assert correr(client)["enviados"] == 0
    assert reloj["avisos"].enviados == []


def test_si_el_aviso_falla_queda_sin_enviar_y_el_proximo_intento_lo_envia(client, entorno):
    turnos, reloj = entorno
    fallido = AvisosQueFallaUnaVez()
    reloj["avisos"] = fallido

    assert correr(client) == {"enviados": 0, "fallidos": 1, "claves": ["reminder-1"]}
    assert turnos.obtener_turno(1).recordatorio.enviado_en is None
    assert fallido.enviados == []

    fallido.falla = False
    assert correr(client) == {"enviados": 1, "fallidos": 0, "claves": ["reminder-1"]}
    assert [d for d, _, _ in fallido.enviados] == [LUCIA]
    assert turnos.obtener_turno(1).recordatorio.enviado_en == AHORA

    assert correr(client)["enviados"] == 0  # and then never again
    assert len(fallido.enviados) == 1


def test_la_clave_de_idempotencia_es_una_por_turno():
    from app.modules.turnos.servicio import TurnosServicio

    assert TurnosServicio.clave_de_idempotencia(7) == "reminder-7"


def test_dos_corridas_juntas_no_envian_dos_veces(entorno):
    turnos, _ = entorno
    assert turnos.reclamar_recordatorio(1, AHORA) is True
    assert turnos.reclamar_recordatorio(1, AHORA) is False
    turnos.liberar_recordatorio(1)
    assert turnos.reclamar_recordatorio(1, AHORA) is True


def test_el_endpoint_rechaza_un_pedido_sin_secreto(client, entorno):
    r = client.post(URL)
    assert r.status_code == 401
    assert r.json()["code"] == "secreto_invalido"
    assert entorno[1]["avisos"].enviados == []


def test_el_endpoint_rechaza_un_secreto_equivocado(client, entorno):
    r = client.post(URL, headers={"X-Scheduler-Secret": "otro"})
    assert r.status_code == 401
    assert entorno[0].obtener_turno(1).recordatorio.enviado_en is None


def test_sin_secreto_configurado_el_endpoint_no_funciona(client, entorno, monkeypatch):
    monkeypatch.setattr(get_settings(), "recordatorios_secret", "")
    r = client.post(URL, headers={"X-Scheduler-Secret": ""})
    assert r.status_code == 503
    assert r.json()["code"] == "recordatorios_no_configurados"
    r = client.post(URL, headers=CABECERA)
    assert r.status_code == 503


def test_el_bucle_viene_apagado_por_defecto():
    assert get_settings().recordatorios_loop is False


def test_el_bucle_corre_el_envio_y_sigue_aunque_una_corrida_falle(monkeypatch):
    import asyncio

    from app.modules.turnos import recordatorios

    corridas = []

    def ejecutar():
        corridas.append(1)
        if len(corridas) == 1:
            raise RuntimeError("falló la base")

    async def dormir(segundos):
        if len(corridas) >= 2:
            raise asyncio.CancelledError
        assert segundos == recordatorios.INTERVALO_MINIMO  # a too short interval is raised

    monkeypatch.setattr(recordatorios, "ejecutar", ejecutar)
    monkeypatch.setattr(recordatorios.asyncio, "sleep", dormir)

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(recordatorios.bucle(1))
    assert len(corridas) == 2
