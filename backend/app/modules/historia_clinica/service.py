from app.core.enums import Rol
from app.core.errors import BusinessRuleError, Forbidden
from app.modules.auditoria.service import record_audit
from app.modules.historia_clinica import repository


def list_doctors() -> list[dict]:
    """Los médicos a los que el paciente puede dar acceso."""
    return [
        {
            "id": doctor["id"],
            "name": _name(doctor),
            "license_number": doctor["license_number"],
        }
        for doctor in repository.list_doctors()
    ]


def list_access(account: dict) -> list[dict]:
    """Los pacientes de la cuenta con los médicos que autorizaron."""
    patients = repository.list_patients_of_account(account["id"])
    if not patients:
        return []
    access = repository.list_access_of_patients([p["id"] for p in patients])
    return [
        {
            "patient_id": patient["id"],
            "patient_name": _name(patient),
            "doctors": [
                {"id": row["doctor_id"], "name": _name(row["users"])}
                for row in access
                if row["patient_id"] == patient["id"]
            ],
        }
        for patient in patients
    ]


def grant_access(account: dict, patient_id: str, doctor_id: str) -> None:
    """Autoriza a un médico a ver la historia clínica del paciente.

    Solo la cuenta del paciente puede hacerlo y no se puede deshacer.
    Queda en la auditoría.
    """
    patient = _own_patient(account, patient_id)
    doctor = repository.find_doctor(doctor_id)
    if doctor is None:
        raise BusinessRuleError("No existe el médico.", 404)
    repository.grant(patient_id, doctor_id)
    record_audit(
        "historia_clinica",
        patient_id,
        "autorizacion",
        account["id"],
        {"paciente": _name(patient), "medico": _name(doctor)},
    )


def list_doctor_patients(doctor: dict) -> list[dict]:
    """Los pacientes que el médico dio de alta o que lo autorizaron."""
    patients = {
        patient["id"]: patient
        for patient in repository.list_patients_registered_by(doctor["id"])
        + repository.list_patients_authorized_to(doctor["id"])
    }
    return [
        {"id": patient["id"], "name": _name(patient), "dni": patient["dni"]}
        for patient in sorted(patients.values(), key=lambda p: (p["last_name"], p["first_name"]))
    ]


def get_record(user: dict, patient_id: str) -> dict:
    """La historia clínica del paciente, si el usuario puede verla.

    La ve la cuenta del paciente, el médico que lo dio de alta y los
    médicos que el paciente autorizó. Cada lectura de un médico queda
    en la auditoría.
    """
    patient = repository.find_patient(patient_id)
    if patient is None:
        raise BusinessRuleError("No existe el paciente.", 404)
    if user["role"] == Rol.PACIENTE:
        allowed = patient["account_user_id"] == user["id"]
    else:
        allowed = patient["registered_by"] == user["id"] or repository.has_access(
            patient_id, user["id"]
        )
    if not allowed:
        raise Forbidden("No tenés autorización para ver esta historia clínica.")
    if user["role"] == Rol.MEDICO_TRATANTE:
        record_audit(
            "historia_clinica",
            patient_id,
            "lectura",
            user["id"],
            {"paciente": _name(patient), "medico": _name(user)},
        )
    return {
        "patient_id": patient_id,
        "patient_name": _name(patient),
        "dni": patient["dni"],
        "birth_date": patient["birth_date"],
        "clinical_summary": repository.find_clinical_summary(patient_id),
    }


def _own_patient(account: dict, patient_id: str) -> dict:
    """El paciente, si es de la cuenta; si no, responde 404."""
    patient = repository.find_patient(patient_id)
    if patient is None or patient["account_user_id"] != account["id"]:
        raise BusinessRuleError("No existe el paciente.", 404)
    return patient


def _name(person: dict) -> str:
    """Nombre y apellido."""
    return f"{person['first_name']} {person['last_name']}"
