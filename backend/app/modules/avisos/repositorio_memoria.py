"""Repositorio de Avisos en memoria, exclusivo para pruebas."""

from dataclasses import replace
from datetime import UTC, datetime
from uuid import uuid4

from app.core.enums import Rol

from app.modules.avisos.repositorio import (
    Destinatario,
    Envio,
    Notificacion,
    RepositorioAvisos,
    verificar_idempotencia,
)


class RepositorioAvisosEnMemoria(RepositorioAvisos):

    def __init__(
        self,
        usuarios: list[Destinatario] | None = None,
    ):
        self.notificaciones: dict[int, Notificacion] = {}
        self.envios: dict[str, Envio] = {}
        self.claves: dict[str, str] = {}

        self.usuarios = {
            usuario.id: usuario
            for usuario in (usuarios or [])
        }

        self._siguiente_id = 1

    def crear_notificacion(
        self,
        usuario_id: str,
        mensaje: str,
        estudio_id: int | None = None,
    ) -> Notificacion:

        if usuario_id not in self.usuarios:
            raise LookupError("El usuario no existe.")

        notificacion = Notificacion(
            id=self._siguiente_id,
            usuario_id=usuario_id,
            estudio_id=estudio_id,
            mensaje=mensaje,
            leida=False,
            creada_en=datetime.now(UTC),
        )

        self.notificaciones[
            notificacion.id
        ] = notificacion

        self._siguiente_id += 1

        return notificacion

    def listar_notificaciones(
        self,
        usuario_id: str,
        limite: int = 50,
        desplazamiento: int = 0,
    ) -> list[Notificacion]:

        if limite <= 0 or desplazamiento < 0:
            raise ValueError("Paginación inválida.")

        notificaciones = sorted(
            (
                n
                for n in self.notificaciones.values()
                if n.usuario_id == usuario_id
            ),
            key=lambda n: (n.creada_en, n.id),
            reverse=True,
        )

        return notificaciones[
            desplazamiento:desplazamiento + limite
        ]

    def obtener_notificacion(
        self,
        notificacion_id: int,
        usuario_id: str,
    ) -> Notificacion | None:

        notificacion = self.notificaciones.get(
            notificacion_id
        )

        if (
            notificacion is None
            or notificacion.usuario_id != usuario_id
        ):
            return None

        return notificacion

    def contar_pendientes(
        self,
        usuario_id: str,
    ) -> int:

        return sum(
            1
            for n in self.notificaciones.values()
            if n.usuario_id == usuario_id
            and not n.leida
        )

    def registrar_envio(
        self,
        clave_idempotencia: str,
        destinatario: str,
        asunto: str,
        notificacion_id: int | None = None,
    ) -> Envio:

        existente = self.obtener_envio_por_clave(
            clave_idempotencia
        )

        if existente is not None:
            verificar_idempotencia(
                existente,
                destinatario,
                asunto,
                notificacion_id,
            )

            return existente

        if (
            notificacion_id is not None
            and notificacion_id
            not in self.notificaciones
        ):
            raise LookupError(
                "La notificación asociada no existe."
            )

        ahora = datetime.now(UTC)

        envio = Envio(
            id=str(uuid4()),
            notificacion_id=notificacion_id,
            clave_idempotencia=clave_idempotencia,
            aviso_externo_id=None,
            destinatario=destinatario,
            asunto=asunto,
            estado="registrado",
            codigo_http=None,
            creado_en=ahora,
            actualizado_en=ahora,
            consultado_en=None,
        )

        self.envios[envio.id] = envio

        self.claves[
            clave_idempotencia
        ] = envio.id

        return envio

    def obtener_envio_por_clave(
        self,
        clave_idempotencia: str,
    ) -> Envio | None:

        envio_id = self.claves.get(
            clave_idempotencia
        )

        if envio_id is None:
            return None

        return self.envios.get(envio_id)

    def obtener_envio(
        self,
        envio_id: str,
    ) -> Envio | None:

        return self.envios.get(envio_id)

    def actualizar_envio(
        self,
        envio_id: str,
        estado: str,
        aviso_externo_id: str | None = None,
        codigo_http: int | None = None,
        consultado_en: datetime | None = None,
    ) -> Envio:

        envio = self.obtener_envio(envio_id)

        if envio is None:
            raise LookupError(
                "El envío indicado no existe."
            )

        actualizado = replace(
            envio,
            estado=estado,
            aviso_externo_id=(
                aviso_externo_id
                if aviso_externo_id is not None
                else envio.aviso_externo_id
            ),
            codigo_http=codigo_http,
            actualizado_en=datetime.now(UTC),
            consultado_en=(
                consultado_en
                if consultado_en is not None
                else envio.consultado_en
            ),
        )

        self.envios[envio_id] = actualizado

        return actualizado

    def listar_envios_pendientes(
        self,
        limite: int = 100,
    ) -> list[Envio]:

        if limite <= 0:
            raise ValueError("Límite inválido.")

        pendientes = sorted(
            (
                envio
                for envio in self.envios.values()
                if envio.estado in {
                    "registrado",
                    "incierto",
                    "pendiente",
                }
            ),
            key=lambda envio: (
                envio.creado_en,
                envio.id,
            ),
        )

        return pendientes[:limite]

    def obtener_usuario_por_email(
        self,
        email: str,
    ) -> Destinatario | None:

        email = email.strip().lower()

        return next(
            (
                usuario
                for usuario in self.usuarios.values()
                if usuario.email.lower() == email
            ),
            None,
        )

    def obtener_usuario(
        self,
        usuario_id: str,
    ) -> Destinatario | None:

        return self.usuarios.get(usuario_id)

    def listar_usuarios_por_rol(
        self,
        rol: Rol,
    ) -> list[Destinatario]:

        return sorted(
            (
                usuario
                for usuario in self.usuarios.values()
                if usuario.rol == rol
                and not usuario.bloqueado
            ),
            key=lambda usuario: usuario.id,
        )