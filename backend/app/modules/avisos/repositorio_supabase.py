"""Persistencia de Avisos mediante las tablas reales de Supabase."""

from datetime import datetime

from postgrest.exceptions import APIError

from app.core.enums import Rol
from app.core.supabase_tables import table
from app.database import supabase_admin

from app.modules.avisos.repositorio import (
    AtomicNotificationResult,
    ConflictoIdempotencia,
    Destinatario,
    Envio,
    Notificacion,
    RepositorioAvisos,
    verificar_idempotencia,
)


NOTIFICATION_COLUMNS = (
    "id,user_id,study_id,message,is_read,created_at"
)

DELIVERY_COLUMNS = (
    "id,notification_id,idempotency_key,"
    "external_notice_id,recipient_email,subject,"
    "status,external_status_code,created_at,"
    "updated_at,last_checked_at"
)

USER_COLUMNS = "id,email,role,blocked"

ESTADOS_PENDIENTES = (
    "registrado",
    "incierto",
    "pendiente",
)


def _fecha(valor: str) -> datetime:
    return datetime.fromisoformat(
        valor.replace("Z", "+00:00")
    )


def _fecha_opcional(
    valor: str | None,
) -> datetime | None:
    return _fecha(valor) if valor else None


def _notificacion(row: dict) -> Notificacion:
    return Notificacion(
        id=row["id"],
        usuario_id=row["user_id"],
        estudio_id=row["study_id"],
        mensaje=row["message"],
        leida=row["is_read"],
        creada_en=_fecha(row["created_at"]),
    )


def _envio(row: dict) -> Envio:
    return Envio(
        id=row["id"],
        notificacion_id=row["notification_id"],
        clave_idempotencia=row["idempotency_key"],
        aviso_externo_id=row["external_notice_id"],
        destinatario=row["recipient_email"],
        asunto=row["subject"],
        estado=row["status"],
        codigo_http=row["external_status_code"],
        creado_en=_fecha(row["created_at"]),
        actualizado_en=_fecha(row["updated_at"]),
        consultado_en=_fecha_opcional(
            row["last_checked_at"]
        ),
    )


def _destinatario(row: dict) -> Destinatario:
    return Destinatario(
        id=row["id"],
        email=row["email"],
        rol=Rol(row["role"]),
        bloqueado=row["blocked"],
    )


class RepositorioAvisosSupabase(RepositorioAvisos):

    def register_notification_delivery_atomic(
        self,
        user_id: str,
        study_id: int | None,
        message: str,
        idempotency_key: str,
        recipient_email: str,
        subject: str,
    ) -> AtomicNotificationResult:
        """Atomically register an internal notification and its delivery."""

        try:
            response = supabase_admin.rpc(
                "register_notification_delivery_atomic",
                {
                    "p_user_id": user_id,
                    "p_study_id": study_id,
                    "p_message": message,
                    "p_idempotency_key": idempotency_key,
                    "p_recipient_email": recipient_email,
                    "p_subject": subject,
                },
            ).execute()

        except APIError as error:
            error_message = error.message or ""

            if error_message == "Notification idempotency conflict":
                raise ConflictoIdempotencia(
                    "Notification idempotency conflict."
                ) from error

            if error_message == "Invalid notification parameters":
                raise ValueError(
                    "Invalid notification parameters."
                ) from error

            if error_message == "Associated notification not found":
                raise LookupError(
                    "Associated notification not found."
                ) from error

            raise

        data = response.data

        if (
            not isinstance(data, dict)
            or not isinstance(data.get("created"), bool)
            or "notification" not in data
            or not isinstance(data.get("delivery"), dict)
        ):
            raise RuntimeError(
                "Invalid atomic notification RPC response."
            )

        notification_row = data["notification"]
        delivery_row = data["delivery"]

        if (
            notification_row is not None
            and not isinstance(notification_row, dict)
        ):
            raise RuntimeError(
                "Invalid notification data in RPC response."
            )

        if data["created"] and notification_row is None:
            raise RuntimeError(
                "A newly created notification cannot be missing."
            )

        notification = (
            _notificacion(notification_row)
            if notification_row is not None
            else None
        )

        delivery = _envio(delivery_row)

        if delivery.notificacion_id != (
            notification.id if notification is not None else None
        ):
            raise RuntimeError(
                "Inconsistent notification delivery association."
            )

        return AtomicNotificationResult(
            created=data["created"],
            notification=notification,
            delivery=delivery,
        )

    def crear_notificacion(
        self,
        usuario_id: str,
        mensaje: str,
        estudio_id: int | None = None,
    ) -> Notificacion:

        response = (
            table("notifications")
            .insert({
                "user_id": usuario_id,
                "study_id": estudio_id,
                "message": mensaje,
            })
            .execute()
        )

        return _notificacion(response.data[0])

    def listar_notificaciones(
        self,
        usuario_id: str,
        limite: int = 50,
        desplazamiento: int = 0,
    ) -> list[Notificacion]:

        if limite <= 0 or desplazamiento < 0:
            raise ValueError("Paginación inválida.")

        response = (
            table("notifications")
            .select(NOTIFICATION_COLUMNS)
            .eq("user_id", usuario_id)
            .order("created_at", desc=True)
            .order("id", desc=True)
            .range(
                desplazamiento,
                desplazamiento + limite - 1,
            )
            .execute()
        )

        return [
            _notificacion(row)
            for row in response.data
        ]

    def obtener_notificacion(
        self,
        notificacion_id: int,
        usuario_id: str,
    ) -> Notificacion | None:

        response = (
            table("notifications")
            .select(NOTIFICATION_COLUMNS)
            .eq("id", notificacion_id)
            .eq("user_id", usuario_id)
            .limit(1)
            .execute()
        )

        return (
            _notificacion(response.data[0])
            if response.data
            else None
        )

    def contar_pendientes(
        self,
        usuario_id: str,
    ) -> int:

        response = (
            table("notifications")
            .select("id", count="exact")
            .eq("user_id", usuario_id)
            .eq("is_read", False)
            .limit(1)
            .execute()
        )

        return int(response.count or 0)

    def registrar_envio(
        self,
        clave_idempotencia: str,
        destinatario: str,
        asunto: str,
        notificacion_id: int | None = None,
    ) -> Envio:

        datos = {
            "idempotency_key": clave_idempotencia,
            "recipient_email": destinatario,
            "subject": asunto,
            "notification_id": notificacion_id,
        }

        # Si la clave existe, no sobrescribe el envío.
        # La restricción UNIQUE evita registros duplicados.
        table("notification_deliveries").upsert(
            datos,
            on_conflict="idempotency_key",
            ignore_duplicates=True,
        ).execute()

        envio = self.obtener_envio_por_clave(
            clave_idempotencia
        )

        if envio is None:
            raise RuntimeError(
                "No se pudo recuperar el envío registrado."
            )

        verificar_idempotencia(
            envio,
            destinatario,
            asunto,
            notificacion_id,
        )

        return envio

    def obtener_envio_por_clave(
        self,
        clave_idempotencia: str,
    ) -> Envio | None:

        response = (
            table("notification_deliveries")
            .select(DELIVERY_COLUMNS)
            .eq(
                "idempotency_key",
                clave_idempotencia,
            )
            .limit(1)
            .execute()
        )

        return (
            _envio(response.data[0])
            if response.data
            else None
        )

    def obtener_envio(
        self,
        envio_id: str,
    ) -> Envio | None:

        response = (
            table("notification_deliveries")
            .select(DELIVERY_COLUMNS)
            .eq("id", envio_id)
            .limit(1)
            .execute()
        )

        return (
            _envio(response.data[0])
            if response.data
            else None
        )

    def actualizar_envio(
        self,
        envio_id: str,
        estado: str,
        aviso_externo_id: str | None = None,
        codigo_http: int | None = None,
        consultado_en: datetime | None = None,
    ) -> Envio:

        campos = {
            "status": estado,
            "external_status_code": codigo_http,
        }

        if aviso_externo_id is not None:
            campos["external_notice_id"] = (
                aviso_externo_id
            )

        if consultado_en is not None:
            campos["last_checked_at"] = (
                consultado_en.isoformat()
            )

        response = (
            table("notification_deliveries")
            .update(campos)
            .eq("id", envio_id)
            .execute()
        )

        if not response.data:
            raise LookupError(
                "El envío indicado no existe."
            )

        return _envio(response.data[0])

    def listar_envios_pendientes(
        self,
        limite: int = 100,
    ) -> list[Envio]:

        if limite <= 0:
            raise ValueError("Límite inválido.")

        response = (
            table("notification_deliveries")
            .select(DELIVERY_COLUMNS)
            .in_(
                "status",
                list(ESTADOS_PENDIENTES),
            )
            .order("created_at")
            .order("id")
            .limit(limite)
            .execute()
        )

        return [
            _envio(row)
            for row in response.data
        ]

    def obtener_usuario_por_email(
        self,
        email: str,
    ) -> Destinatario | None:

        response = (
            table("users")
            .select(USER_COLUMNS)
            .eq("email", email.strip().lower())
            .limit(1)
            .execute()
        )

        return (
            _destinatario(response.data[0])
            if response.data
            else None
        )

    def obtener_usuario(
        self,
        usuario_id: str,
    ) -> Destinatario | None:

        response = (
            table("users")
            .select(USER_COLUMNS)
            .eq("id", usuario_id)
            .limit(1)
            .execute()
        )

        return (
            _destinatario(response.data[0])
            if response.data
            else None
        )

    def listar_usuarios_por_rol(
        self,
        rol: Rol,
    ) -> list[Destinatario]:

        usuarios = []
        desplazamiento = 0
        limite = 500

        while True:
            response = (
                table("users")
                .select(USER_COLUMNS)
                .eq("role", rol.value)
                .eq("blocked", False)
                .order("id")
                .range(
                    desplazamiento,
                    desplazamiento + limite - 1,
                )
                .execute()
            )

            usuarios.extend(
                _destinatario(row)
                for row in response.data
            )

            if len(response.data) < limite:
                break

            desplazamiento += limite

        return usuarios