"""Development-only authentication bypass.

With DEV_AUTH=true, the backend accepts X-Dev-Role and optionally
X-Dev-User, resolving the selected identity against Supabase.

NEVER enable it outside a developer's machine.
"""

import logging

from fastapi import Request

from app.core.config import get_settings
from app.core.enums import Rol
from app.core.errors import Forbidden, InvalidSession
from app.modules.acceso import repository as user_repository

ROLE_HEADER = "X-Dev-Role"
USER_HEADER = "X-Dev-User"

logger = logging.getLogger("genlab.dev_auth")

# Persistent development accounts registered in Supabase.
_DEMO_EMAILS = {
    Rol.ADMINISTRADOR_GENERAL: "admin.demo@example.com",
    Rol.ADMINISTRATIVO_LABORATORIO: "administrativo.demo@example.com",
    Rol.BIOINFORMATICO: "bioinformatico.demo@example.com",
    Rol.GERENTE_MEDICO: "gerente.demo@example.com",
    Rol.MEDICO_TRATANTE: "medico.demo@example.com",
    Rol.PACIENTE: "paciente.demo@example.com",
    Rol.TRANSPORTISTA: "transportista.demo@example.com",
}


def is_enabled() -> bool:
    return get_settings().dev_auth is True


def warn_if_enabled() -> None:
    if is_enabled():
        logger.warning(
            "DEV_AUTH está activo: el backend acepta el encabezado %s "
            "sin contraseña. Usarlo solo en desarrollo.",
            ROLE_HEADER,
        )


def user_from_request(request: Request) -> dict | None:
    """Resolve a development identity against the persistent users table."""

    if not is_enabled():
        return None

    value = request.headers.get(ROLE_HEADER)

    if not value:
        return None

    try:
        role = Rol(value)
    except ValueError:
        raise InvalidSession("El rol de desarrollo no es válido.") from None

    email = request.headers.get(USER_HEADER) or _DEMO_EMAILS[role]

    user = user_repository.find_by_email(email)

    if user is None:
        raise InvalidSession(
            "El usuario de desarrollo no existe en Supabase."
        )

    if user["blocked"]:
        raise InvalidSession(
            "El usuario de desarrollo está bloqueado."
        )

    if user["role"] != role.value:
        raise Forbidden(
            "El usuario de desarrollo no pertenece al rol seleccionado."
        )

    # Only bypass the initial password change in development.
    # The persistent user record is not modified.
    return {
        **user,
        "must_change_password": False,
    }