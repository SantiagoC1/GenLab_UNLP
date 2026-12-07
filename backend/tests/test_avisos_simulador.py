import pytest

from app.integrations.avisos import (
    AvisosError,
    AvisosSimulador,
    DestinatarioAviso,
)


@pytest.fixture
def simulador():
    return AvisosSimulador()


def crear(
    simulador,
    clave="evento-123",
    mensaje="Tu estudio está disponible.",
):
    return simulador.crear_aviso(
        asunto="Notificación de GenLab",
        mensaje=mensaje,
        destinatarios=[
            DestinatarioAviso(
                destino="paciente@example.com"
            )
        ],
        clave_idempotencia=clave,
        referencia="ESTUDIO-123",
    )


def test_compatibilidad_con_consumidores_existentes(simulador):
    assert simulador.enviar_aviso(
        "paciente@example.com",
        "mail",
        "Mensaje de prueba",
    ) is True


def test_crear_aviso(simulador):
    resultado = crear(simulador)

    assert resultado.id
    assert resultado.estado == "pendiente"
    assert resultado.creado is True


def test_consultar_aviso(simulador):
    resultado = crear(simulador)

    aviso = simulador.consultar_aviso(resultado.id)

    assert aviso["id"] == resultado.id
    assert aviso["estado"] == "pendiente"
    assert len(aviso["envios"]) == 1

    assert (
        aviso["envios"][0]["destino"]
        == "paciente@example.com"
    )


def test_idempotencia(simulador):
    primero = crear(simulador)
    segundo = crear(simulador)

    assert primero.id == segundo.id
    assert primero.creado is True
    assert segundo.creado is False


def test_conflicto_de_idempotencia(simulador):
    crear(simulador)

    with pytest.raises(AvisosError) as exc:
        crear(
            simulador,
            mensaje="Otro mensaje",
        )

    assert exc.value.status_externo == 409


def test_eventos_distintos(simulador):
    primero = crear(simulador, clave="evento-1")
    segundo = crear(simulador, clave="evento-2")

    assert primero.id != segundo.id


def test_aviso_inexistente(simulador):
    with pytest.raises(AvisosError) as exc:
        simulador.consultar_aviso("inexistente")

    assert exc.value.status_externo == 404


@pytest.mark.parametrize(
    "asunto, mensaje, clave",
    [
        ("", "Mensaje", "evento-1"),
        ("A" * 201, "Mensaje", "evento-1"),
        ("Asunto", "", "evento-1"),
        ("Asunto", "M" * 10001, "evento-1"),
        ("Asunto", "Mensaje", ""),
        ("Asunto", "Mensaje", "C" * 201),
    ],
)
def test_campos_invalidos(
    simulador,
    asunto,
    mensaje,
    clave,
):
    with pytest.raises(ValueError):
        simulador.crear_aviso(
            asunto=asunto,
            mensaje=mensaje,
            destinatarios=[
                DestinatarioAviso(
                    destino="paciente@example.com"
                )
            ],
            clave_idempotencia=clave,
        )


def test_sin_destinatarios(simulador):
    with pytest.raises(ValueError):
        simulador.crear_aviso(
            asunto="Asunto",
            mensaje="Mensaje",
            destinatarios=[],
            clave_idempotencia="evento-1",
        )


def test_demasiados_destinatarios(simulador):
    destinatarios = [
        DestinatarioAviso(
            destino=f"usuario{i}@example.com"
        )
        for i in range(51)
    ]

    with pytest.raises(ValueError):
        simulador.crear_aviso(
            asunto="Asunto",
            mensaje="Mensaje",
            destinatarios=destinatarios,
            clave_idempotencia="evento-1",
        )