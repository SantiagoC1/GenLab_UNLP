from fastapi import APIRouter, Depends

from app.core.enums import Rol
from app.core.security import require_role
from app.core.validation import raise_if_invalid
from app.modules.auditoria import service
from app.modules.auditoria.schemas import AuditEntryOut
from app.modules.auditoria.validate import validate_entity_filter

router = APIRouter(prefix="/auditoria", tags=["auditoria"])

ADMIN_ONLY = require_role(Rol.ADMINISTRADOR_GENERAL)


@router.get("", response_model=list[AuditEntryOut])
def list_audit(
    entity: str | None = None,
    entity_id: str | None = None,
    _admin: dict = Depends(ADMIN_ONLY),
):
    """Las últimas modificaciones, de todas las entidades o de una (y de un solo id)."""
    raise_if_invalid(validate_entity_filter(entity))
    return service.list_entries(entity, entity_id)
