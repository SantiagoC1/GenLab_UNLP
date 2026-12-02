"""Amounts in ARS: the single place where the budget (USD) is converted to what is charged."""

from decimal import ROUND_HALF_UP, Decimal

from app.core.config import get_settings

CENTS = Decimal("0.01")


def usd_rate() -> Decimal:
    return Decimal(str(get_settings().mercadopago_usd_rate))


def convertir_a_ars(importe_usd: int, rate: Decimal | None = None) -> Decimal:
    """USD amount times the configured rate (`MERCADOPAGO_USD_RATE`), to the cent."""
    rate = usd_rate() if rate is None else rate
    return (Decimal(importe_usd) * rate).quantize(CENTS, ROUND_HALF_UP)


def importe_ars(importe_usd: int | None) -> float | None:
    return None if importe_usd is None else float(convertir_a_ars(importe_usd))


def total_pagado_ars(
    importe_usd: int, cuotas: int | None, valor_cuota: float | None, rate: Decimal | None = None
) -> float:
    """What the patient actually paid: with installments, the installments times their value
    (it includes the financing of Mercado Pago); otherwise the amount charged."""
    if cuotas is not None and cuotas > 1 and valor_cuota is not None:
        return float((Decimal(cuotas) * Decimal(str(valor_cuota))).quantize(CENTS, ROUND_HALF_UP))
    return float(convertir_a_ars(importe_usd, rate))
