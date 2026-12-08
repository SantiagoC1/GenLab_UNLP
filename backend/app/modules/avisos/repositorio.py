"""Contrato de persistencia del módulo de Avisos."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime

from app.core.enums import Rol


@dataclass(frozen=True)
class Notificacion:
    id: int
    usuario_id: str
    estudio_id: int | None
    mensaje: str
    leida: bool
    creada_en: datetime


@dataclass(frozen=True)
class Envio:
    id: str
    notificacion_id: int | None
    clave_idempotencia: str
    aviso_externo_id: str | None
    destinatario: str
    asunto: str
    estado: str
    codigo_http: int | None
    creado_en: datetime
    actualizado_en: datetime
    consultado_en: datetime | None


@dataclass(frozen=True)
class AtomicNotificationResult:
    created: bool
    notification: Notificacion | None
    delivery: Envio


@dataclass(frozen=True)
class Destinatario:
    id: str
    email: str
    rol: Rol
    bloqueado: bool


class RepositorioAvisos(ABC):

    @abstractmethod
    def register_notification_delivery_atomic(
        self,
        user_id: str,
        study_id: int | None,
        message: str,
        idempotency_key: str,
        recipient_email: str,
        subject: str,
    ) -> AtomicNotificationResult: ...

    @abstractmethod
    def crear_notificacion(
        self,
        usuario_id: str,
        mensaje: str,
        estudio_id: int | None = None,
    ) -> Notificacion: ...

    @abstractmethod
    def listar_notificaciones(
        self,
        usuario_id: str,
        limite: int = 50,
        desplazamiento: int = 0,
    ) -> list[Notificacion]: ...

    @abstractmethod
    def obtener_notificacion(
        self,
        notificacion_id: int,
        usuario_id: str,
    ) -> Notificacion | None: ...

    @abstractmethod
    def contar_pendientes(
        self,
        usuario_id: str,
    ) -> int: ...

    @abstractmethod
    def registrar_envio(
        self,
        clave_idempotencia: str,
        destinatario: str,
        asunto: str,
        notificacion_id: int | None = None,
    ) -> Envio: ...

    @abstractmethod
    def obtener_envio_por_clave(
        self,
        clave_idempotencia: str,
    ) -> Envio | None: ...

    @abstractmethod
    def obtener_envio(
        self,
        envio_id: str,
    ) -> Envio | None: ...

    @abstractmethod
    def actualizar_envio(
        self,
        envio_id: str,
        estado: str,
        aviso_externo_id: str | None = None,
        codigo_http: int | None = None,
        consultado_en: datetime | None = None,
    ) -> Envio: ...

    @abstractmethod
    def listar_envios_pendientes(
        self,
        limite: int = 100,
    ) -> list[Envio]: ...

    @abstractmethod
    def obtener_usuario_por_email(
        self,
        email: str,
    ) -> Destinatario | None: ...

    @abstractmethod
    def obtener_usuario(
        self,
        usuario_id: str,
    ) -> Destinatario | None: ...

    @abstractmethod
    def listar_usuarios_por_rol(
        self,
        rol: Rol,
    ) -> list[Destinatario]: ...


class ConflictoIdempotencia(Exception):
    """La clave ya fue utilizada con otros datos de envío."""


def verificar_idempotencia(
    envio: Envio,
    destinatario: str,
    asunto: str,
    notificacion_id: int | None,
) -> None:
    if (
        envio.destinatario != destinatario
        or envio.asunto != asunto
        or envio.notificacion_id != notificacion_id
    ):
        raise ConflictoIdempotencia(
            "La clave de idempotencia ya pertenece a otro envío."
        )


def obtener_repositorio() -> RepositorioAvisos:
    """La persistencia real es independiente de DEV_AUTH."""
    from app.modules.avisos.repositorio_supabase import (
        RepositorioAvisosSupabase,
    )

    return RepositorioAvisosSupabase()