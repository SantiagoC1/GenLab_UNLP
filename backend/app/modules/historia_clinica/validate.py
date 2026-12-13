from app.modules.historia_clinica.schemas import AccessData


def validate_access(data: AccessData) -> list[str]:
    """Valida que se indiquen el paciente y el médico."""
    errors = []
    if not data.patient_id:
        errors.append("Indicá el paciente.")
    if not data.doctor_id:
        errors.append("Indicá el médico.")
    return errors
