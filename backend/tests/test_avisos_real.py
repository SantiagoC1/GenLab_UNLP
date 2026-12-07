import json
from types import SimpleNamespace

import httpx
import pytest

from app.integrations import avisos
from app.integrations.avisos import (
    AvisoCreado,
    AvisosError,
    AvisosReal,
    AvisosSimulador,
    DestinatarioAviso,
    obtener_avisos,
)


AVISO_ID = "696a0cfc-1234-4321-9876-123456789abc"
URL = "https://avisos.test/functions/v1"
API_KEY = "clave-exclusiva-de-pruebas"


@pytest.fixture(autouse=True)
def configurar(monkeypatch):
    settings = SimpleNamespace(
        avisos_url=URL,
        avisos_api_key=API_KEY,
        integracion_avisos="real",
    )

    monkeypatch.setattr(
        avisos,
        "get_settings",
        lambda: settings,
    )

    return settings


@pytest.fixture
def destinatarios():
    return [
        DestinatarioAviso(
            destino="paciente@example.com",
            canal="mail",
        )
    ]


def crear(adaptador, destinatarios):
    return adaptador.crear_aviso(
        asunto="Resultado disponible",
        mensaje="Consultá tu estudio en GenLab.",
        destinatarios=destinatarios,
        clave_idempotencia="resultado-123",
        referencia="ESTUDIO-123",
    )


def test_crear_aviso_real(destinatarios):
    def handler(request):
        assert request.method == "POST"
        assert str(request.url) == f"{URL}/avisos"

        assert request.headers["X-API-Key"] == API_KEY

        assert (
            request.headers["Idempotency-Key"]
            == "resultado-123"
        )

        assert json.loads(request.content) == {
            "asunto": "Resultado disponible",
            "mensaje": "Consultá tu estudio en GenLab.",
            "referencia": "ESTUDIO-123",
            "destinatarios": [
                {
                    "canal": "email",
                    "destino": "paciente@example.com",
                }
            ],
        }

        return httpx.Response(
            202,
            json={
                "id": AVISO_ID,
                "estado": "pendiente",
                "creado": True,
            },
        )

    with httpx.Client(
        transport=httpx.MockTransport(handler)
    ) as client:
        resultado = crear(
            AvisosReal(client),
            destinatarios,
        )

    assert resultado == AvisoCreado(
        id=AVISO_ID,
        estado="pendiente",
        creado=True,
    )


def test_reintento_idempotente(destinatarios):
    claves = []

    def handler(request):
        claves.append(request.headers["Idempotency-Key"])

        nuevo = len(claves) == 1

        return httpx.Response(
            202 if nuevo else 200,
            json={
                "id": AVISO_ID,
                "estado": "pendiente" if nuevo else "enviado",
                "creado": nuevo,
            },
        )

    with httpx.Client(
        transport=httpx.MockTransport(handler)
    ) as client:
        adaptador = AvisosReal(client)

        primero = crear(adaptador, destinatarios)
        segundo = crear(adaptador, destinatarios)

    assert primero.id == segundo.id
    assert primero.creado is True
    assert segundo.creado is False
    assert claves == ["resultado-123", "resultado-123"]


@pytest.mark.parametrize(
    "status",
    [400, 401, 403, 404, 409, 413, 415, 500],
)
def test_errores_http(status, destinatarios):
    def handler(request):
        return httpx.Response(
            status,
            json={"error": "Error externo"},
        )

    with httpx.Client(
        transport=httpx.MockTransport(handler)
    ) as client:
        with pytest.raises(AvisosError) as exc:
            crear(AvisosReal(client), destinatarios)

    assert exc.value.status_externo == status
    assert exc.value.resultado_incierto == (status >= 500)


def test_error_de_conexion(destinatarios):
    def handler(request):
        raise httpx.ConnectError(
            "Sin conexión",
            request=request,
        )

    with httpx.Client(
        transport=httpx.MockTransport(handler)
    ) as client:
        with pytest.raises(AvisosError):
            crear(AvisosReal(client), destinatarios)


def test_timeout_resultado_incierto(destinatarios):
    def handler(request):
        raise httpx.ReadTimeout(
            "Tiempo de espera agotado",
            request=request,
        )

    with httpx.Client(
        transport=httpx.MockTransport(handler)
    ) as client:
        with pytest.raises(AvisosError) as exc:
            crear(AvisosReal(client), destinatarios)

    assert exc.value.resultado_incierto is True


@pytest.mark.parametrize(
    "respuesta",
    [
        {},
        {"id": "invalido"},
        {
            "id": AVISO_ID,
            "estado": "desconocido",
            "creado": True,
        },
        {
            "id": AVISO_ID,
            "estado": "pendiente",
            "creado": "true",
        },
    ],
)
def test_respuesta_invalida(respuesta, destinatarios):
    def handler(request):
        return httpx.Response(202, json=respuesta)

    with httpx.Client(
        transport=httpx.MockTransport(handler)
    ) as client:
        with pytest.raises(AvisosError) as exc:
            crear(AvisosReal(client), destinatarios)

    assert exc.value.resultado_incierto is True


def test_consultar_aviso():
    def handler(request):
        assert request.method == "GET"

        assert (
            str(request.url)
            == f"{URL}/avisos/{AVISO_ID}"
        )

        assert request.headers["X-API-Key"] == API_KEY

        return httpx.Response(
            200,
            json={
                "id": AVISO_ID,
                "asunto": "Resultado disponible",
                "estado": "enviado",
                "envios": [
                    {
                        "destino": "paciente@example.com",
                        "estado": "enviado",
                        "intentos": 1,
                        "ultimo_error": None,
                    }
                ],
            },
        )

    with httpx.Client(
        transport=httpx.MockTransport(handler)
    ) as client:
        resultado = AvisosReal(client).consultar_aviso(
            AVISO_ID
        )

    assert resultado["estado"] == "enviado"
    assert resultado["envios"][0]["intentos"] == 1


@pytest.mark.parametrize("canal", ["mail", "email"])
def test_compatibilidad_enviar_aviso(canal):
    def handler(request):
        pedido = json.loads(request.content)

        assert pedido["destinatarios"][0]["canal"] == "email"

        return httpx.Response(
            202,
            json={
                "id": AVISO_ID,
                "estado": "pendiente",
                "creado": True,
            },
        )

    with httpx.Client(
        transport=httpx.MockTransport(handler)
    ) as client:
        resultado = AvisosReal(client).enviar_aviso(
            "paciente@example.com",
            canal,
            "Mensaje de prueba",
        )

    assert resultado is True


def test_enviar_aviso_devuelve_false_si_falla():
    def handler(request):
        return httpx.Response(
            500,
            json={"error": "Servicio no disponible"},
        )

    with httpx.Client(
        transport=httpx.MockTransport(handler)
    ) as client:
        resultado = AvisosReal(client).enviar_aviso(
            "paciente@example.com",
            "email",
            "Mensaje",
        )

    assert resultado is False


@pytest.mark.parametrize(
    "destino, canal",
    [
        ("administrativo_laboratorio", "email"),
        ("correo-invalido", "email"),
        ("paciente@example.com", "sms"),
        ("paciente@example.com", "whatsapp"),
    ],
)
def test_destinatario_o_canal_invalido(destino, canal):
    def handler(request):
        pytest.fail("No debería realizar una solicitud HTTP")

    with httpx.Client(
        transport=httpx.MockTransport(handler)
    ) as client:
        resultado = AvisosReal(client).enviar_aviso(
            destino,
            canal,
            "Mensaje",
        )

    assert resultado is False


def test_sin_api_key(configurar, destinatarios):
    configurar.avisos_api_key = ""

    def handler(request):
        pytest.fail("No debería realizar una solicitud HTTP")

    with httpx.Client(
        transport=httpx.MockTransport(handler)
    ) as client:
        with pytest.raises(AvisosError):
            crear(AvisosReal(client), destinatarios)


def test_factory_real():
    assert isinstance(obtener_avisos(), AvisosReal)


def test_factory_simulador(configurar):
    configurar.integracion_avisos = "simulador"

    assert isinstance(
        obtener_avisos(),
        AvisosSimulador,
    )