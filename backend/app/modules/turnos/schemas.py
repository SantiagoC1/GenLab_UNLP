from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.core.enums import EstadoEstudio
from app.modules.turnos.reglas import ARG


class LaboratorioSalida(BaseModel):
    id: int
    nombre: str
    direccion: str
    provincia: str
    latitud: float
    longitud: float
    proximo_turno: datetime | None = None


class TurnosLibresSalida(BaseModel):
    laboratorio_id: int
    fecha: date
    turnos: list[datetime]
    motivo: str | None = None


class EstudioHabilitadoSalida(BaseModel):
    estudio_id: int
    estado: EstadoEstudio
    # Why the study can book: it is Pagado, Autorizado or has a new booking enabled.
    motivo: Literal["pagado", "autorizado", "nueva_reserva"]
    inasistencias: int = 0
    # Set while a resampling waits for the patient to book (M6-RF10).
    remuestreo_motivo: str | None = None


class ReservarEntrada(BaseModel):
    estudio_id: int
    laboratorio_id: int
    inicio: datetime

    @field_validator("inicio")
    @classmethod
    def _con_zona_horaria(cls, inicio: datetime) -> datetime:
        # A start without a time zone is read in Argentine time.
        return inicio if inicio.tzinfo else inicio.replace(tzinfo=ARG)


class TurnoSalida(BaseModel):
    id: int
    estudio_id: int
    laboratorio: LaboratorioSalida
    inicio: datetime
    estado: str
    recordatorio_para: datetime | None
    puede_cancelar: bool
    # Published from the booking while the appointment is valid (M6-RF4).
    orden_extraccion_url: str | None = None
    consentimiento_url: str | None = None


class CancelacionSalida(BaseModel):
    turno: TurnoSalida
    estudio_estado: EstadoEstudio
    # True when the appointment time had already passed: it is counted as an absence (scenario 22).
    como_inasistencia: bool = False
    inasistencias: int | None = None


class AgendaSalida(BaseModel):
    """An appointment as the extraction lab sees it."""

    turno_id: int
    estudio_id: int
    paciente: str
    laboratorio: str
    inicio: datetime
    ya_paso: bool
    inasistencias: int


class InasistenciaSalida(BaseModel):
    turno: TurnoSalida
    estudio_estado: EstadoEstudio
    inasistencias: int
    limite: int
    limite_alcanzado: bool
    paciente_avisado: bool


class NotificacionMuestraEntrada(BaseModel):
    """What the extraction lab tells us: the study and the volume of the sample."""

    estudio_id: int
    volumen_ml: float = Field(gt=0, le=50)


class RemuestreoSalida(BaseModel):
    remuestreo_id: int
    estudio_id: int
    estado: EstadoEstudio
    motivo: str
    detalle: str
    medico_avisado: bool
    paciente_avisado: bool


class RemuestreoPorAdnEntrada(BaseModel):
    expected_analysis_id: int = Field(gt=0)
    detalle: str | None = Field(default=None, max_length=300)


class RemuestreoAdministrativoEntrada(BaseModel):
    """Why a new sample is needed (one of two reasons) and the detail of the user."""

    motivo: Literal["mala_calidad_de_muestra", "adn_desnaturalizado"]
    detalle: str = Field(min_length=3, max_length=300)


class RemuestreoPendienteSalida(BaseModel):
    remuestreo_id: int
    motivo: str
    detalle: str
    pedido_en: datetime


class EstudioRemuestreableSalida(BaseModel):
    """A study on which the administrative user can ask for a resampling."""

    estudio_id: int
    paciente: str
    dni: str
    estado: EstadoEstudio
    remuestreo_pendiente: RemuestreoPendienteSalida | None = None


class MuestraRecibidaSalida(BaseModel):
    estudio_id: int
    estado: EstadoEstudio
    muestra_id: int
    volumen_ml: float
    listo_para_retirar: bool
