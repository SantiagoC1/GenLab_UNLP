"""Service for internal notifications and external MA7 deliveries."""

from datetime import UTC, datetime, timedelta

from app.core.enums import Rol
from app.integrations.avisos import (
    AvisosError,
    AvisosIntegracion,
    DestinatarioAviso,
    construir_pedido,
    obtener_avisos,
)
from app.modules.avisos.repositorio import (
    Destinatario,
    Envio,
    Notificacion,
    RepositorioAvisos,
    ConflictoIdempotencia,
    obtener_repositorio,
)


ESTADOS_EXTERNOS = frozenset({
    "pendiente",
    "enviado",
    "parcial",
    "fallido",
})

INTERVALO_CONSULTA = timedelta(minutes=1)


class ServicioAvisos:

    def __init__(
        self,
        repositorio: RepositorioAvisos,
        integracion: AvisosIntegracion,
    ):
        self.repositorio = repositorio
        self.integracion = integracion

    # ========================================================
    # INTERNAL NOTIFICATIONS
    # ========================================================

    def crear_notificacion(
        self,
        usuario_id: str,
        mensaje: str,
        estudio_id: int | None = None,
    ) -> Notificacion:

        mensaje = mensaje.strip()

        if not mensaje:
            raise ValueError(
                "El mensaje no puede estar vacío."
            )

        usuario = self.repositorio.obtener_usuario(
            usuario_id
        )

        if usuario is None:
            raise LookupError(
                "El usuario destinatario no existe."
            )

        return self.repositorio.crear_notificacion(
            usuario_id=usuario_id,
            mensaje=mensaje,
            estudio_id=estudio_id,
        )

    def notify_study(
        self,
        recipient: str,
        message: str,
        study_id: int,
        event_key: str,
    ) -> bool:

        if study_id <= 0:
            raise ValueError("Invalid study identifier.")

        return self._notify_recipient(
            recipient=recipient,
            message=message,
            event_key=event_key,
            study_id=study_id,
        )

    def notify_user(
        self,
        recipient: str,
        message: str,
        event_key: str,
    ) -> bool:

        return self._notify_recipient(
            recipient=recipient,
            message=message,
            event_key=event_key,
            study_id=None,
        )

    def _notify_recipient(
        self,
        recipient: str,
        message: str,
        event_key: str,
        study_id: int | None,
    ) -> bool:

        user = self.obtener_destinatario_por_email(
            recipient
        )

        if user is None:
            raise LookupError(
                "Notification recipient not found."
            )

        if user.bloqueado:
            return False

        message = message.strip()

        subject = "Notificación de GenLab"

        idempotency_key = (
            f"genlab-{event_key}-{user.id}"
        )

        reference = (
            f"STUDY-{study_id}"
            if study_id is not None
            else None
        )

        recipients = [
            DestinatarioAviso(
                destino=user.email,
                canal="email",
            )
        ]

        construir_pedido(
            asunto=subject,
            mensaje=message,
            destinatarios=recipients,
            clave_idempotencia=idempotency_key,
            referencia=reference,
        )

        try:
            result = (
                self.repositorio.register_notification_delivery_atomic(
                    user_id=user.id,
                    study_id=study_id,
                    message=message,
                    idempotency_key=idempotency_key,
                    recipient_email=user.email,
                    subject=subject,
                )
            )

        except ConflictoIdempotencia as error:
            raise ValueError(
                "The event does not match the existing notification."
            ) from error

        delivery = self._send_registered_delivery(
            delivery=result.delivery,
            message=message,
            reference=reference,
        )

        return delivery.estado in {
            "pendiente",
            "enviado",
        }

    def notify_role(
        self,
        role: str,
        message: str,
        study_id: int,
    ) -> bool:
        """Create internal study notifications for active users of a role."""

        if study_id <= 0:
            raise ValueError(
                "Invalid study identifier."
            )

        message = message.strip()

        if not message:
            raise ValueError(
                "Notification message cannot be empty."
            )

        recipients = self.listar_destinatarios_por_rol(
            Rol(role)
        )

        active_recipients = {
            recipient.id: recipient
            for recipient in recipients
            if not recipient.bloqueado
        }

        if not active_recipients:
            return False

        all_notified = True

        for recipient in active_recipients.values():

            try:
                self.crear_notificacion(
                    usuario_id=recipient.id,
                    mensaje=message,
                    estudio_id=study_id,
                )

            except Exception:
                all_notified = False

        return all_notified

    def listar_notificaciones(
        self,
        usuario_id: str,
        limite: int = 50,
        desplazamiento: int = 0,
    ) -> list[Notificacion]:

        if not 1 <= limite <= 100:
            raise ValueError(
                "El límite debe estar entre 1 y 100."
            )

        if desplazamiento < 0:
            raise ValueError(
                "El desplazamiento no puede ser negativo."
            )

        return self.repositorio.listar_notificaciones(
            usuario_id=usuario_id,
            limite=limite,
            desplazamiento=desplazamiento,
        )

    def obtener_notificacion(
        self,
        notificacion_id: int,
        usuario_id: str,
    ) -> Notificacion | None:

        return self.repositorio.obtener_notificacion(
            notificacion_id=notificacion_id,
            usuario_id=usuario_id,
        )

    def contar_pendientes(
        self,
        usuario_id: str,
    ) -> int:

        return self.repositorio.contar_pendientes(
            usuario_id
        )

    # ========================================================
    # RECIPIENT RESOLUTION
    # ========================================================

    def obtener_destinatario(
        self,
        usuario_id: str,
    ) -> Destinatario:

        usuario = self.repositorio.obtener_usuario(
            usuario_id
        )

        if usuario is None:
            raise LookupError(
                "El usuario destinatario no existe."
            )

        return usuario

    def obtener_destinatario_por_email(
        self,
        email: str,
    ) -> Destinatario | None:

        return self.repositorio.obtener_usuario_por_email(
            email
        )

    def listar_destinatarios_por_rol(
        self,
        rol: Rol,
    ) -> list[Destinatario]:

        return self.repositorio.listar_usuarios_por_rol(
            rol
        )

    # ========================================================
    # EXTERNAL DELIVERIES
    # ========================================================

    def enviar_correo(
        self,
        destinatario: str,
        asunto: str,
        mensaje: str,
        clave_idempotencia: str,
        notificacion_id: int | None = None,
        referencia: str | None = None,
    ) -> Envio:

        destinatario = destinatario.strip()

        destinatarios = [
            DestinatarioAviso(
                destino=destinatario,
                canal="email",
            )
        ]

        # Validate the request before registering the delivery.
        construir_pedido(
            asunto=asunto,
            mensaje=mensaje,
            destinatarios=destinatarios,
            clave_idempotencia=clave_idempotencia,
            referencia=referencia,
        )

        envio = self.repositorio.registrar_envio(
            clave_idempotencia=clave_idempotencia,
            destinatario=destinatario,
            asunto=asunto,
            notificacion_id=notificacion_id,
        )

        return self._send_registered_delivery(
            delivery=envio,
            message=mensaje,
            reference=referencia,
        )

    def _send_registered_delivery(
        self,
        delivery: Envio,
        message: str,
        reference: str | None = None,
    ) -> Envio:

        current_delivery = self.repositorio.obtener_envio(
            delivery.id
        )

        if current_delivery is None:
            raise LookupError(
                "Registered delivery not found."
            )

        delivery = current_delivery

        # A request already accepted by MA7 must not be resent.
        if delivery.aviso_externo_id is not None:
            return delivery

        # A definitive rejection requires review.
        if delivery.estado == "rechazado":
            return delivery

        recipients = [
            DestinatarioAviso(
                destino=delivery.destinatario,
                canal="email",
            )
        ]

        try:
            result = self.integracion.crear_aviso(
                asunto=delivery.asunto,
                mensaje=message,
                destinatarios=recipients,
                clave_idempotencia=delivery.clave_idempotencia,
                referencia=reference,
            )

        except AvisosError as error:

            status = (
                "incierto"
                if error.resultado_incierto
                else "rechazado"
            )

            return self.repositorio.actualizar_envio(
                envio_id=delivery.id,
                estado=status,
                codigo_http=error.status_externo,
            )

        return self.repositorio.actualizar_envio(
            envio_id=delivery.id,
            estado=result.estado,
            aviso_externo_id=result.id,
            consultado_en=datetime.now(UTC),
        )
    # ========================================================
    # DELIVERY STATUS TRACKING
    # ========================================================

    def consultar_estado_envio(
        self,
        envio_id: str,
    ) -> Envio:

        envio = self.repositorio.obtener_envio(
            envio_id
        )

        if envio is None:
            raise LookupError(
                "El envío indicado no existe."
            )

        # An external identifier is required to query MA7.
        if envio.aviso_externo_id is None:
            return envio

        # Final delivery states do not require further queries.
        if envio.estado != "pendiente":
            return envio

        ahora = datetime.now(UTC)

        if (
            envio.consultado_en is not None
            and ahora - envio.consultado_en
            < INTERVALO_CONSULTA
        ):
            return envio

        try:

            resultado = self.integracion.consultar_aviso(
                envio.aviso_externo_id
            )

        except AvisosError as error:

            # A failed status query does not imply delivery failure.
            return self.repositorio.actualizar_envio(
                envio_id=envio.id,
                estado=envio.estado,
                codigo_http=error.status_externo,
                consultado_en=ahora,
            )

        estado = resultado["estado"]

        if estado not in ESTADOS_EXTERNOS:
            raise AvisosError()

        return self.repositorio.actualizar_envio(
            envio_id=envio.id,
            estado=estado,
            aviso_externo_id=envio.aviso_externo_id,
            consultado_en=ahora,
        )


# ============================================================
# SERVICE FACTORY
# ============================================================


def obtener_servicio() -> ServicioAvisos:

    return ServicioAvisos(
        repositorio=obtener_repositorio(),
        integracion=obtener_avisos(),
    )


# ============================================================
# ACCOUNT CREDENTIAL NOTIFICATIONS
# ============================================================


def send_account_credentials(
    user_id: str,
    email: str,
    message: str,
) -> bool:

    service = obtener_servicio()

    delivery = service.enviar_correo(
        destinatario=email,
        asunto="Credenciales de acceso a GenLab",
        mensaje=message,
        clave_idempotencia=(
            f"genlab-account-credentials-{user_id}"
        ),
        referencia=f"ACCOUNT-{user_id}",
    )

    return delivery.estado in {
        "pendiente",
        "enviado",
    }


# ============================================================
# PERSISTENT NOTIFICATION ADAPTER
# ============================================================


class PersistentStudyNotifications(AvisosIntegracion):

    def __init__(
        self,
        service: ServicioAvisos,
    ):
        self.service = service

    def enviar_aviso(
        self,
        destinatario: str,
        canal: str,
        mensaje: str,
    ) -> bool:

        return self.service.integracion.enviar_aviso(
            destinatario,
            canal,
            mensaje,
        )

    def notify_study(
        self,
        recipient: str,
        message: str,
        study_id: int,
        event_key: str,
    ) -> bool:

        return self.service.notify_study(
            recipient=recipient,
            message=message,
            study_id=study_id,
            event_key=event_key,
        )

    def notify_user(
        self,
        recipient: str,
        message: str,
        event_key: str,
    ) -> bool:

        return self.service.notify_user(
            recipient=recipient,
            message=message,
            event_key=event_key,
        )

    def notify_role(
        self,
        role: str,
        message: str,
        study_id: int,
    ) -> bool:

        return self.service.notify_role(
            role=role,
            message=message,
            study_id=study_id,
        )


def build_study_notifications(
    integration: AvisosIntegracion,
) -> PersistentStudyNotifications:

    service = ServicioAvisos(
        repositorio=obtener_repositorio(),
        integracion=integration,
    )

    return PersistentStudyNotifications(service)