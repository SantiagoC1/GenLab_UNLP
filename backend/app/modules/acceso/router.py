from uuid import UUID

from fastapi import APIRouter, Depends

from app.core.enums import Rol
from app.core.security import get_session_user, require_role
from app.core.validation import raise_if_invalid
from app.modules.acceso import service
from app.modules.acceso.catalogs import ADMIN_CREATABLE_ROLES, SELF_SIGNUP_ROLES
from app.modules.acceso.schemas import (
    ChangePasswordData,
    CreateUserData,
    LoginData,
    RegisterData,
    VerifyCodeData,
)
from app.modules.acceso.validate import (
    validate_code,
    validate_login,
    validate_password_change,
    validate_user_data,
)

router = APIRouter(prefix="/acceso", tags=["acceso"])

ADMIN_ONLY = require_role(Rol.ADMINISTRADOR_GENERAL)


def _session_response(token: str, user: dict) -> dict:
    return {
        "access_token": token,
        "token_type": "bearer",
        "role": user["role"],
        "must_change_password": user["must_change_password"],
    }


@router.get("/catalogs")
def get_catalogs():
    """Especialidades y provincias, para los formularios."""
    return service.get_catalogs()


@router.post("/register", status_code=201)
def register(data: RegisterData):
    data = data.model_dump()
    raise_if_invalid(validate_user_data(data, SELF_SIGNUP_ROLES, with_password=True))
    service.register_user(data)
    return {"state": "pending_approval"}


@router.post("/login")
def login(data: LoginData):
    data = data.model_dump()  # convierte a diccionario para trabajar en otras funciones
    raise_if_invalid(validate_login(data))
    result = service.login_user(
        data["email"], data["password"], data["device_id"], data["allowed_roles"]
    )
    if result["state"] == "authenticated":
        session = _session_response(result["token"], result["user"])
        return {"state": "authenticated", "session": session, "challenge": None}
    return {"state": "code_sent", "session": None, "challenge": result["challenge"]}


@router.post("/verify-code")
def verify_code(data: VerifyCodeData):
    data = data.model_dump()
    raise_if_invalid(validate_code(data))
    token, user = service.verify_login_code(
        data["email"], data["code"], data["challenge"], data["device_id"]
    )
    return _session_response(token, user)


@router.post("/change-password")
def change_password(data: ChangePasswordData, user: dict = Depends(get_session_user)):
    data = data.model_dump()
    raise_if_invalid(validate_password_change(data))
    service.change_password(user, data["current_password"], data["new_password"])
    return {"state": "password_changed"}


@router.get("/users")
def list_users(admin_user: dict = Depends(ADMIN_ONLY)):
    return service.list_users()


@router.post("/users", status_code=201)
def create_user(data: CreateUserData, admin_user: dict = Depends(ADMIN_ONLY)):
    data = data.model_dump()
    raise_if_invalid(validate_user_data(data, ADMIN_CREATABLE_ROLES, with_password=False))
    return service.create_user_as_admin(data, admin_user)


@router.post("/users/{user_id}/approve")
def approve_user(user_id: UUID, admin_user: dict = Depends(ADMIN_ONLY)):
    return service.approve_user(str(user_id))


@router.post("/users/{user_id}/reject")
def reject_user(user_id: UUID, admin_user: dict = Depends(ADMIN_ONLY)):
    service.reject_user(str(user_id))
    return {"state": "rejected"}


@router.post("/users/{user_id}/unblock")
def unblock_user(user_id: UUID, admin_user: dict = Depends(ADMIN_ONLY)):
    return service.unblock_user(str(user_id))
