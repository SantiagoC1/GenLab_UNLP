from app.database import supabase_admin

PATIENT_COLUMNS = "id, account_user_id, registered_by, first_name, last_name, dni, birth_date"


def list_patients_of_account(account_id: str) -> list[dict]:
    """Los pacientes que maneja esa cuenta (el propio o los hijos)."""
    return (
        supabase_admin.table("patients")
        .select(PATIENT_COLUMNS)
        .eq("account_user_id", account_id)
        .order("last_name")
        .execute()
        .data
    )


def find_patient(patient_id: str) -> dict | None:
    """El paciente con ese id, sin el resumen clínico, o None."""
    rows = (
        supabase_admin.table("patients")
        .select(PATIENT_COLUMNS)
        .eq("id", patient_id)
        .limit(1)
        .execute()
        .data
    )
    return rows[0] if rows else None


def find_clinical_summary(patient_id: str) -> str:
    """El resumen de historia clínica del paciente."""
    rows = (
        supabase_admin.table("patients")
        .select("clinical_summary")
        .eq("id", patient_id)
        .execute()
        .data
    )
    return rows[0]["clinical_summary"]


def list_patients_registered_by(doctor_id: str) -> list[dict]:
    """Los pacientes que dio de alta ese médico."""
    return (
        supabase_admin.table("patients")
        .select(PATIENT_COLUMNS)
        .eq("registered_by", doctor_id)
        .execute()
        .data
    )


def list_patients_authorized_to(doctor_id: str) -> list[dict]:
    """Los pacientes que autorizaron a ese médico."""
    rows = (
        supabase_admin.table("clinical_record_access")
        .select(f"patients({PATIENT_COLUMNS})")
        .eq("doctor_id", doctor_id)
        .execute()
        .data
    )
    return [row["patients"] for row in rows]


def list_access_of_patients(patient_ids: list[str]) -> list[dict]:
    """Los médicos autorizados de esos pacientes, con su nombre."""
    return (
        supabase_admin.table("clinical_record_access")
        .select("patient_id, doctor_id, users(first_name, last_name)")
        .in_("patient_id", patient_ids)
        .execute()
        .data
    )


def has_access(patient_id: str, doctor_id: str) -> bool:
    """Dice si el paciente autorizó a ese médico."""
    rows = (
        supabase_admin.table("clinical_record_access")
        .select("doctor_id")
        .eq("patient_id", patient_id)
        .eq("doctor_id", doctor_id)
        .execute()
        .data
    )
    return bool(rows)


def list_doctors() -> list[dict]:
    """Los médicos tratantes con cuenta aprobada."""
    return (
        supabase_admin.table("users")
        .select("id, first_name, last_name, license_number")
        .eq("role", "medico_tratante")
        .eq("approved", True)
        .order("last_name")
        .execute()
        .data
    )


def find_doctor(doctor_id: str) -> dict | None:
    """El médico tratante con ese id, o None."""
    rows = (
        supabase_admin.table("users")
        .select("id, first_name, last_name")
        .eq("id", doctor_id)
        .eq("role", "medico_tratante")
        .limit(1)
        .execute()
        .data
    )
    return rows[0] if rows else None


def grant(patient_id: str, doctor_id: str) -> None:
    """Autoriza al médico; si ya estaba autorizado no hace nada."""
    supabase_admin.table("clinical_record_access").upsert(
        {"patient_id": patient_id, "doctor_id": doctor_id}
    ).execute()
