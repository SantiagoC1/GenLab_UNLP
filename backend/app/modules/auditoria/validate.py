ENTITIES = ("paciente", "familiares", "historia_clinica", "estudio", "lote")


def validate_entity_filter(entity: str | None) -> list[str]:
    """Valida el tipo de entidad por el que se filtra, si se manda."""
    if entity is not None and entity not in ENTITIES:
        return ["El tipo de entidad no es válido."]
    return []
