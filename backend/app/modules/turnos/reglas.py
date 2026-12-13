"""Rules of the extraction appointment books (M6-RF2).

The extraction labs do not work inside the platform, so their free appointments are generated
with one rule: 15 minutes each, for one person, Monday to Friday from 9:00 to 18:00, never on a
holiday. A booked appointment is the only thing that is stored.
"""

import logging
from datetime import date, datetime, time, timedelta, timezone

logger = logging.getLogger(__name__)

# Argentina has no daylight saving time, so a fixed offset is enough.
ARG = timezone(timedelta(hours=-3), "ART")

DURACION = timedelta(minutes=15)
APERTURA = time(9, 0)
CIERRE = time(18, 0)
# M6-RF8: at this many absences the patient is told; nothing is blocked until P2 is resolved.
LIMITE_INASISTENCIAS = 5
# Reasons of a resampling (M6-RF10). The volume of a sample is only recorded: it decides nothing.
MOTIVO_ADN = "adn_desnaturalizado"  # reported by the bioinformatician
MOTIVO_CALIDAD = "mala_calidad_de_muestra"  # the sample arrived to Korea in bad condition
MOTIVOS_REMUESTREO = (MOTIVO_CALIDAD, MOTIVO_ADN)
# [assumption] How far ahead an appointment can be booked.
HORIZONTE_DIAS = 60

# [assumption] National holidays of 2026, 2027 and 2028, to be checked against the official
# calendar. 2026 includes the moved ones and the bridge days that were decreed.
# 2027 and 2028 follow Ley 27.399: the fixed holidays stay on their date; Güemes (17/6), 17/8,
# 12/10 and 20/11 move to the previous Monday if they fall on a Tuesday or Wednesday, and to the
# next Monday if they fall on a Thursday or Friday. Carnival and Good Friday come from Easter
# (28/3/2027 and 16/4/2028). DOUBT: the "días no laborables con fines turísticos" (bridge days)
# of 2027 and 2028 are decreed later by the government, so they are NOT listed. Holy Thursday is
# a non-working day, not a holiday, and is not listed either. Add them when they are decreed.
# A day of a year that is not loaded here is NOT a holiday, and `es_feriado` logs a warning.
FERIADOS = frozenset(
    {
        date(2026, 1, 1),
        date(2026, 2, 16),
        date(2026, 2, 17),
        date(2026, 3, 23),
        date(2026, 3, 24),
        date(2026, 4, 2),
        date(2026, 4, 3),
        date(2026, 5, 1),
        date(2026, 5, 25),
        date(2026, 6, 15),
        date(2026, 6, 20),
        date(2026, 7, 9),
        date(2026, 7, 10),
        date(2026, 8, 17),
        date(2026, 10, 12),
        date(2026, 11, 23),
        date(2026, 12, 7),
        date(2026, 12, 8),
        date(2026, 12, 25),
        # 2027
        date(2027, 1, 1),
        date(2027, 2, 8),  # Carnival
        date(2027, 2, 9),  # Carnival
        date(2027, 3, 24),
        date(2027, 3, 26),  # Good Friday
        date(2027, 4, 2),
        date(2027, 5, 1),
        date(2027, 5, 25),
        date(2027, 6, 21),  # Güemes (17/6, a Thursday, moves to the next Monday)
        date(2027, 6, 20),
        date(2027, 7, 9),
        date(2027, 8, 16),  # San Martín (17/8, a Tuesday, moves to the previous Monday)
        date(2027, 10, 11),  # Día de la Diversidad Cultural (12/10, a Tuesday, moves back)
        date(2027, 11, 20),
        date(2027, 12, 8),
        date(2027, 12, 25),
        # 2028
        date(2028, 1, 1),
        date(2028, 2, 28),  # Carnival
        date(2028, 2, 29),  # Carnival
        date(2028, 3, 24),
        date(2028, 4, 2),
        date(2028, 4, 14),  # Good Friday
        date(2028, 5, 1),
        date(2028, 5, 25),
        date(2028, 6, 17),  # Güemes (a Saturday, it stays)
        date(2028, 6, 20),
        date(2028, 7, 9),
        date(2028, 8, 21),  # San Martín (17/8, a Thursday, moves to the next Monday)
        date(2028, 10, 16),  # Diversidad Cultural (12/10, a Thursday, moves to the next Monday)
        date(2028, 11, 20),
        date(2028, 12, 8),
        date(2028, 12, 25),
    }
)

ANIOS_CON_FERIADOS = frozenset(d.year for d in FERIADOS)
_anios_advertidos: set[int] = set()


def es_feriado(dia: date) -> bool:
    """Whether the day is a national holiday.

    A year whose holidays are not loaded has no holiday at all, so the failure is made visible:
    a warning (once per year) tells that the list has to be extended.
    """
    if dia.year not in ANIOS_CON_FERIADOS and dia.year not in _anios_advertidos:
        _anios_advertidos.add(dia.year)
        logger.warning(
            "The holidays of %s are not loaded (see FERIADOS in turnos/reglas.py): "
            "no day of that year is treated as a holiday.",
            dia.year,
        )
    return dia in FERIADOS


def ahora() -> datetime:
    """The current time in Argentina. A dependency, so the tests can fix the clock."""
    return datetime.now(ARG)


def motivo_sin_turnos(dia: date) -> str | None:
    """Why there are no appointments that day, or None if the lab works."""
    if dia.weekday() >= 5:
        return "Los laboratorios atienden de lunes a viernes."
    if es_feriado(dia):
        return "Ese día es feriado."
    return None


def turnos_del_dia(dia: date) -> list[datetime]:
    """Every appointment start of the day (empty on weekends and holidays)."""
    if motivo_sin_turnos(dia) is not None:
        return []
    inicio = datetime.combine(dia, APERTURA, tzinfo=ARG)
    cierre = datetime.combine(dia, CIERRE, tzinfo=ARG)
    turnos = []
    while inicio + DURACION <= cierre:
        turnos.append(inicio)
        inicio += DURACION
    return turnos


def es_turno_valido(inicio: datetime) -> bool:
    """True if the start is one of the slots the rule generates."""
    local = inicio.astimezone(ARG)
    return local in turnos_del_dia(local.date())


def ultimo_dia_reservable(hoy: date) -> date:
    return hoy + timedelta(days=HORIZONTE_DIAS)
