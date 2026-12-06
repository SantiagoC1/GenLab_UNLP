"""Appointments, samples and extraction labs in memory.

Only for `DEV_AUTH=true` (the demo data) and the tests: the real storage is
`repositorio_supabase.py`.
"""

from datetime import datetime, timedelta

from app.core.errors import BusinessRuleError
from app.modules.turnos.repositorio import (
    AUSENTE,
    CANCELADO,
    PROGRAMADO,
    Laboratorio,
    Muestra,
    Recordatorio,
    RepositorioTurnos,
    Turno,
    TurnoOcupado,
)

# Approximate center of each province: the labs are spread around it.
CENTROS = {
    "Buenos Aires": (-36.60, -60.00),
    "Catamarca": (-28.47, -65.78),
    "Chaco": (-27.45, -58.99),
    "Chubut": (-43.30, -65.10),
    "Ciudad Autónoma de Buenos Aires": (-34.60, -58.38),
    "Córdoba": (-31.42, -64.18),
    "Corrientes": (-27.47, -58.83),
    "Entre Ríos": (-31.73, -60.53),
    "Formosa": (-26.18, -58.17),
    "Jujuy": (-24.19, -65.30),
    "La Pampa": (-36.62, -64.29),
    "La Rioja": (-29.41, -66.86),
    "Mendoza": (-32.89, -68.84),
    "Misiones": (-27.37, -55.90),
    "Neuquén": (-38.95, -68.06),
    "Río Negro": (-40.80, -63.00),
    "Salta": (-24.78, -65.41),
    "San Juan": (-31.54, -68.54),
    "San Luis": (-33.30, -66.34),
    "Santa Cruz": (-51.62, -69.22),
    "Santa Fe": (-31.63, -60.70),
    "Santiago del Estero": (-27.78, -64.26),
    "Tierra del Fuego": (-54.80, -68.30),
    "Tucumán": (-26.82, -65.22),
}
CANTIDAD_DE_LABORATORIOS = 100  # M6-RF1: there are 100 in the country
_DESVIOS = ((0.0, 0.0), (0.12, 0.10), (-0.10, 0.15), (0.08, -0.12), (-0.14, -0.08))


def laboratorios_de_ejemplo() -> list[Laboratorio]:
    """The 100 extraction labs, spread over the provinces."""
    provincias = list(CENTROS)
    laboratorios = []
    for i in range(CANTIDAD_DE_LABORATORIOS):
        provincia = provincias[i % len(provincias)]
        numero = i // len(provincias) + 1
        latitud, longitud = CENTROS[provincia]
        d_lat, d_lon = _DESVIOS[(numero - 1) % len(_DESVIOS)]
        laboratorios.append(
            Laboratorio(
                id=i + 1,
                nombre=f"Laboratorio de extracción {provincia} {numero}",
                direccion=f"Av. San Martín {100 * numero}, {provincia}",
                provincia=provincia,
                latitud=round(latitud + d_lat, 4),
                longitud=round(longitud + d_lon, 4),
            )
        )
    return laboratorios


class RepositorioTurnosEnMemoria(RepositorioTurnos):
    def __init__(self) -> None:
        self.laboratorios = {lab.id: lab for lab in laboratorios_de_ejemplo()}
        self.turnos: dict[int, Turno] = {}
        self.muestras: list[Muestra] = []

    def listar_laboratorios(self, provincia: str | None = None) -> list[Laboratorio]:
        return [lab for lab in self.laboratorios.values() if provincia in (None, lab.provincia)]

    def obtener_laboratorio(self, laboratorio_id: int) -> Laboratorio | None:
        return self.laboratorios.get(laboratorio_id)

    def ocupados(self, laboratorio_id: int, desde: datetime, hasta: datetime) -> set[datetime]:
        return {
            t.inicio
            for t in self.turnos.values()
            if t.laboratorio_id == laboratorio_id
            and t.estado != CANCELADO
            and desde <= t.inicio < hasta
        }

    def ocupados_de_laboratorios(
        self, laboratorio_ids: list[int], desde: datetime, hasta: datetime
    ) -> dict[int, set[datetime]]:
        return {lab_id: self.ocupados(lab_id, desde, hasta) for lab_id in laboratorio_ids}

    def crear_turno(
        self,
        estudio_id: int,
        laboratorio_id: int,
        inicio: datetime,
        creado_en: datetime,
        recordatorio: Recordatorio,
    ) -> Turno:
        if self.ocupados(laboratorio_id, inicio, inicio + timedelta(minutes=1)):
            raise TurnoOcupado
        turno = Turno(
            len(self.turnos) + 1,
            estudio_id,
            laboratorio_id,
            inicio,
            PROGRAMADO,
            creado_en,
            recordatorio,
        )
        self.turnos[turno.id] = turno
        return turno

    def obtener_turno(self, turno_id: int) -> Turno | None:
        return self.turnos.get(turno_id)

    def marcar_turno(self, turno_id: int, estado: str, anular_recordatorio: bool = False) -> Turno:
        turno = self.turnos[turno_id]
        if turno.estado != PROGRAMADO:
            raise BusinessRuleError(
                f"El turno está {turno.estado}: ya no se puede cambiar.", code="turno_no_vigente"
            )
        turno.estado = estado
        if anular_recordatorio:
            turno.recordatorio.anulado = True
        return turno

    def listar_recordatorios_pendientes(self) -> list[Turno]:
        return [
            t
            for t in self.turnos.values()
            if t.estado == PROGRAMADO
            and not t.recordatorio.anulado
            and t.recordatorio.enviado_en is None
        ]

    def reclamar_recordatorio(self, turno_id: int, ahora: datetime) -> bool:
        turno = self.turnos.get(turno_id)
        if (
            turno is None
            or turno.estado != PROGRAMADO
            or turno.recordatorio.anulado
            or turno.recordatorio.enviado_en is not None
        ):
            return False
        turno.recordatorio.enviado_en = ahora
        return True

    def liberar_recordatorio(self, turno_id: int) -> None:
        turno = self.turnos.get(turno_id)
        if turno is not None:
            turno.recordatorio.enviado_en = None

    def turno_vigente_de_estudio(self, estudio_id: int) -> Turno | None:
        return next(
            (
                t
                for t in self.turnos.values()
                if t.estudio_id == estudio_id and t.estado == PROGRAMADO
            ),
            None,
        )

    def registrar_muestra(self, estudio_id: int, volumen_ml: float, tomada_en: datetime) -> Muestra:
        muestra = Muestra(len(self.muestras) + 1, estudio_id, volumen_ml, tomada_en)
        self.muestras.append(muestra)
        return muestra

    def listar_muestras(self, estudio_id: int) -> list[Muestra]:
        return [m for m in self.muestras if m.estudio_id == estudio_id]

    def listar_programados(self) -> list[Turno]:
        return sorted(
            (t for t in self.turnos.values() if t.estado == PROGRAMADO), key=lambda t: t.inicio
        )

    def contar_inasistencias(self, estudio_id: int) -> int:
        return sum(
            1 for t in self.turnos.values() if t.estudio_id == estudio_id and t.estado == AUSENTE
        )

    def listar_de_estudios(self, estudio_ids: list[int]) -> list[Turno]:
        return sorted(
            (t for t in self.turnos.values() if t.estudio_id in estudio_ids),
            key=lambda t: t.id,
            reverse=True,
        )


_repositorio = RepositorioTurnosEnMemoria()


def repositorio_en_memoria() -> RepositorioTurnosEnMemoria:
    """The one shared instance, so the demo data lives as long as the process."""
    return _repositorio
