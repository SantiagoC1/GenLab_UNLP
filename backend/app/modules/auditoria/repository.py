from app.database import supabase_admin

MAX_ENTRIES = 200


def insert(row: dict) -> None:
    """Guarda una entrada de auditoría."""
    supabase_admin.table("audit_log").insert(row).execute()


def list_entries(entity: str | None, entity_id: str | None = None) -> list[dict]:
    """Las últimas entradas, de la más nueva a la más vieja.

    Con `entity` trae solo las de ese tipo. Incluye el nombre de quien
    hizo el cambio.
    """
    query = (
        supabase_admin.table("audit_log")
        .select("id, entity, entity_id, action, changed_at, details, users(first_name, last_name)")
        .order("changed_at", desc=True)
        .order("id", desc=True)
        .limit(MAX_ENTRIES)
    )
    if entity:
        query = query.eq("entity", entity)
    if entity_id:
        query = query.eq("entity_id", entity_id)
    return query.execute().data
