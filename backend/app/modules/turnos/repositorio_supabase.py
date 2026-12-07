"""Extraction labs, appointments and blood samples, stored in Supabase.

Tables `extraction_labs`, `appointments` and `samples`. Only booked appointments are stored.
Two unique indexes of `appointments` keep the rules even when two requests arrive together:

* `appointments_one_per_slot` (lab and start, while not Cancelado): one person per slot. The
  second booking of the same slot fails with a unique violation, which is reported as
  `TurnoOcupado`. Cancelling an appointment (status Cancelado) leaves the index, so the slot is
  free again.
* `appointments_one_active_per_study`: a study has a single Programado appointment.

The state of the study is never written here: the service changes it through the studies
repository, which goes through `change_study_state`.
"""

from datetime import UTC, datetime

from postgrest.exceptions import APIError

from app.core.errors import BusinessRuleError
from app.core.supabase_tables import table
from app.modules.turnos.reglas import ARG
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

UNIQUE_VIOLATION = "23505"
ONE_ACTIVE_PER_STUDY = "appointments_one_active_per_study"

LAB_COLUMNS = "id, name, address, province, latitude, longitude"
APPOINTMENT_COLUMNS = (
    "id, study_id, lab_id, starts_at, status, created_at, reminder_at, reminder_cancelled"
)
SAMPLE_COLUMNS = "id, study_id, volume_ml, taken_at, appointment_id"


def _utc(value: datetime) -> str:
    return value.astimezone(UTC).isoformat()


def _local(value: str) -> datetime:
    """A timestamp of the database, in Argentine time (what the API always answered)."""
    return datetime.fromisoformat(value).astimezone(ARG)


def _laboratorio(row: dict) -> Laboratorio:
    return Laboratorio(
        id=row["id"],
        nombre=row["name"],
        direccion=row["address"],
        provincia=row["province"],
        latitud=float(row["latitude"]),
        longitud=float(row["longitude"]),
    )


def _turno(row: dict) -> Turno:
    inicio = _local(row["starts_at"])
    creado_en = _local(row["created_at"])
    return Turno(
        id=row["id"],
        estudio_id=row["study_id"],
        laboratorio_id=row["lab_id"],
        inicio=inicio,
        estado=row["status"],
        creado_en=creado_en,
        recordatorio=Recordatorio(
            # A row without reminder (made before the column existed) reminds from its creation.
            enviar_en=_local(row["reminder_at"]) if row["reminder_at"] else creado_en,
            anulado=bool(row["reminder_cancelled"]),
        ),
    )


def _muestra(row: dict) -> Muestra:
    return Muestra(
        id=row["id"],
        estudio_id=row["study_id"],
        volumen_ml=float(row["volume_ml"]),
        tomada_en=_local(row["taken_at"]),
        appointment_id=row.get("appointment_id"),
    )


class RepositorioTurnosSupabase(RepositorioTurnos):
    # --- extraction labs ------------------------------------------------------------------

    def listar_laboratorios(self, provincia: str | None = None) -> list[Laboratorio]:
        query = table("extraction_labs").select(LAB_COLUMNS)
        if provincia is not None:
            query = query.eq("province", provincia)
        return [_laboratorio(row) for row in query.order("id").execute().data]

    def obtener_laboratorio(self, laboratorio_id: int) -> Laboratorio | None:
        rows = (
            table("extraction_labs")
            .select(LAB_COLUMNS)
            .eq("id", laboratorio_id)
            .limit(1)
            .execute()
            .data
        )
        return _laboratorio(rows[0]) if rows else None

    # --- the books -------------------------------------------------------------------------

    def ocupados(self, laboratorio_id: int, desde: datetime, hasta: datetime) -> set[datetime]:
        return self.ocupados_de_laboratorios([laboratorio_id], desde, hasta)[laboratorio_id]

    def ocupados_de_laboratorios(
        self, laboratorio_ids: list[int], desde: datetime, hasta: datetime
    ) -> dict[int, set[datetime]]:
        ocupados: dict[int, set[datetime]] = {lab_id: set() for lab_id in laboratorio_ids}
        if not laboratorio_ids:
            return ocupados
        rows = (
            table("appointments")
            .select("lab_id, starts_at")
            .in_("lab_id", sorted(set(laboratorio_ids)))
            .neq("status", CANCELADO)
            .gte("starts_at", _utc(desde))
            .lt("starts_at", _utc(hasta))
            .execute()
            .data
        )
        for row in rows:
            ocupados[row["lab_id"]].add(_local(row["starts_at"]))
        return ocupados

    def crear_turno(
        self,
        estudio_id: int,
        laboratorio_id: int,
        inicio: datetime,
        creado_en: datetime,
        recordatorio: Recordatorio,
    ) -> Turno:
        fila = {
            "study_id": estudio_id,
            "lab_id": laboratorio_id,
            "starts_at": _utc(inicio),
            "status": PROGRAMADO,
            "created_at": _utc(creado_en),
            "reminder_at": _utc(recordatorio.enviar_en),
            "reminder_cancelled": recordatorio.anulado,
        }
        try:
            creado = table("appointments").insert(fila).execute().data[0]
        except APIError as error:
            if error.code != UNIQUE_VIOLATION:
                raise
            # Which index said no? The study already has its appointment, or the slot is taken.
            if ONE_ACTIVE_PER_STUDY in f"{error.message} {error.details}":
                raise BusinessRuleError(
                    "El estudio ya tiene un turno de extracción.", code="ya_tiene_turno"
                ) from None
            raise TurnoOcupado from None
        return _turno(creado)

    def obtener_turno(self, turno_id: int) -> Turno | None:
        rows = (
            table("appointments")
            .select(APPOINTMENT_COLUMNS)
            .eq("id", turno_id)
            .limit(1)
            .execute()
            .data
        )
        return _turno(rows[0]) if rows else None

    def marcar_turno(self, turno_id: int, estado: str, anular_recordatorio: bool = False) -> Turno:
        cambios: dict = {"status": estado}
        if anular_recordatorio:
            cambios["reminder_cancelled"] = True
        # Only a Programado appointment changes: if another request got there first, nothing
        # is updated and it is reported (the same cancellation twice must not be applied twice).
        rows = (
            table("appointments")
            .update(cambios)
            .eq("id", turno_id)
            .eq("status", PROGRAMADO)
            .execute()
            .data
        )
        if not rows:
            raise BusinessRuleError(
                "El turno ya no está vigente: no se puede cambiar.", code="turno_no_vigente"
            )
        return _turno(rows[0])

    def turno_vigente_de_estudio(self, estudio_id: int) -> Turno | None:
        rows = (
            table("appointments")
            .select(APPOINTMENT_COLUMNS)
            .eq("study_id", estudio_id)
            .eq("status", PROGRAMADO)
            .limit(1)
            .execute()
            .data
        )
        return _turno(rows[0]) if rows else None

    def listar_programados(self) -> list[Turno]:
        rows = (
            table("appointments")
            .select(APPOINTMENT_COLUMNS)
            .eq("status", PROGRAMADO)
            .order("starts_at")
            .order("id")
            .execute()
            .data
        )
        return [_turno(row) for row in rows]

    def contar_inasistencias(self, estudio_id: int) -> int:
        rows = (
            table("appointments")
            .select("id")
            .eq("study_id", estudio_id)
            .eq("status", AUSENTE)
            .execute()
            .data
        )
        return len(rows)

    def listar_de_estudios(self, estudio_ids: list[int]) -> list[Turno]:
        if not estudio_ids:
            return []
        rows = (
            table("appointments")
            .select(APPOINTMENT_COLUMNS)
            .in_("study_id", sorted(set(estudio_ids)))
            .order("id", desc=True)
            .execute()
            .data
        )
        return [_turno(row) for row in rows]

    # --- blood samples ---------------------------------------------------------------------

    def registrar_muestra(
        self,
        estudio_id: int,
        volumen_ml: float,
        tomada_en: datetime,
        appointment_id: int | None = None,
    ) -> Muestra:
        row = {
            "study_id": estudio_id,
            "volume_ml": volumen_ml,
            "taken_at": _utc(tomada_en),
            "appointment_id": appointment_id,
        }

        return _muestra(
            table("samples").insert(row).execute().data[0]
        )

    def listar_muestras(self, estudio_id: int) -> list[Muestra]:
        rows = (
            table("samples")
            .select(SAMPLE_COLUMNS)
            .eq("study_id", estudio_id)
            .order("taken_at")
            .order("id")
            .execute()
            .data
        )

        return [_muestra(row) for row in rows]

    def list_due_reminders(
        self,
        now: datetime,
    ) -> list[Turno]:

        appointments: list[Turno] = []
        page_size = 500
        offset = 0
        timestamp = _utc(now)

        while True:

            rows = (
                table("appointments")
                .select(APPOINTMENT_COLUMNS)
                .eq("status", PROGRAMADO)
                .eq("reminder_cancelled", False)
                .lte("reminder_at", timestamp)
                .gt("starts_at", timestamp)
                .order("reminder_at")
                .order("id")
                .range(offset, offset + page_size - 1)
                .execute()
                .data
            )

            appointments.extend(
                _turno(row)
                for row in rows
            )

            if len(rows) < page_size:
                break

            offset += page_size

        return appointments
