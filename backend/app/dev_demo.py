"""Optional in-memory demo dataset.

The demo dataset is independent from the development authentication
bypass and is disabled by default.
"""

from datetime import UTC, datetime

from app.core import dev_auth
from app.core.config import get_settings
from app.modules.presupuesto_pago.repositorio import obtener_repositorio
from app.modules.presupuesto_pago.tarifa import calcular_importe


def seed_presupuestos() -> None:
    """Populate example budgets for development demonstrations."""

    estudios = obtener_repositorio()

    for estudio_id in (1, 2):
        estudio = estudios.obtener(estudio_id)

        if estudio is not None and not estudio.tiene_presupuesto:
            estudios.guardar_presupuesto(
                estudio_id,
                calcular_importe(len(estudio.genes)),
                datetime.now(UTC),
            )


def seed_demo() -> bool:
    """Load the demo dataset only when explicitly enabled in development."""

    if not dev_auth.is_enabled():
        return False

    if not get_settings().dev_seed_demo:
        return False

    seed_presupuestos()

    return True
