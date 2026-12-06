"""Triggers of the reminder dispatcher (M6-RF4): a loop started with the app, and the secret check
of the endpoint that an external scheduler calls. The sending itself is
`TurnosServicio.enviar_recordatorios_vencidos`."""

import asyncio
import hmac
import logging

from app.core.config import get_settings
from app.core.errors import BusinessRuleError
from app.integrations.avisos import obtener_avisos
from app.modules.presupuesto_pago.repositorio import obtener_repositorio as obtener_estudios
from app.modules.turnos import reglas
from app.modules.turnos.remuestreos import obtener_repositorio as obtener_remuestreos
from app.modules.turnos.repositorio import obtener_repositorio
from app.modules.turnos.servicio import TurnosServicio

logger = logging.getLogger("genlab.recordatorios")
INTERVALO_MINIMO = 30


def exigir_secreto(recibido: str | None) -> None:
    """Rejects a call without the scheduler secret, or with a wrong one."""
    esperado = get_settings().recordatorios_secret
    if not esperado:
        raise BusinessRuleError(
            "El envío de recordatorios no está configurado.",
            status_code=503,
            code="recordatorios_no_configurados",
        )
    if not recibido or not hmac.compare_digest(recibido.encode(), esperado.encode()):
        raise BusinessRuleError(
            "Falta el secreto del programador de tareas o no es el correcto.",
            status_code=401,
            code="secreto_invalido",
        )


def ejecutar():
    """One run, outside a request: builds the service with the real repositories and clock."""
    servicio = TurnosServicio(
        obtener_repositorio(),
        obtener_estudios(),
        obtener_avisos(),
        reglas.ahora(),
        obtener_remuestreos(),
    )
    return servicio.enviar_recordatorios_vencidos()


async def bucle(intervalo_segundos: int) -> None:
    """Runs the dispatcher every `intervalo_segundos`. A failed run is logged and the loop goes on."""
    intervalo = max(intervalo_segundos, INTERVALO_MINIMO)
    while True:
        try:
            resumen = await asyncio.to_thread(ejecutar)
            if resumen.enviados or resumen.fallidos:
                logger.info(
                    "recordatorios: %s enviados, %s fallidos", resumen.enviados, resumen.fallidos
                )
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("recordatorios: la corrida falló")
        await asyncio.sleep(intervalo)
