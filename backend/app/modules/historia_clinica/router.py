from fastapi import APIRouter, Depends

from app.core.enums import Rol
from app.core.security import require_role
from app.core.validation import raise_if_invalid
from app.modules.historia_clinica import service
from app.modules.historia_clinica.schemas import (
    AccessData,
    ClinicalRecordOut,
    DoctorOut,
    DoctorPatientOut,
    PatientAccessOut,
)
from app.modules.historia_clinica.validate import validate_access

router = APIRouter(prefix="/historia_clinica", tags=["historia_clinica"])

PATIENT_ONLY = require_role(Rol.PACIENTE)
DOCTOR_ONLY = require_role(Rol.MEDICO_TRATANTE)
RECORD_USERS = require_role(Rol.MEDICO_TRATANTE, Rol.PACIENTE)


@router.get("/doctors", response_model=list[DoctorOut])
def list_doctors(_patient: dict = Depends(PATIENT_ONLY)):
    """Los médicos a los que se puede autorizar."""
    return service.list_doctors()


@router.get("/access", response_model=list[PatientAccessOut])
def list_access(patient: dict = Depends(PATIENT_ONLY)):
    """Los pacientes de la cuenta y quién puede ver su historia clínica."""
    return service.list_access(patient)


@router.post("/access", response_model=list[PatientAccessOut], status_code=201)
def grant_access(body: AccessData, patient: dict = Depends(PATIENT_ONLY)):
    """Autoriza a un médico a ver la historia clínica."""
    raise_if_invalid(validate_access(body))
    service.grant_access(patient, body.patient_id, body.doctor_id)
    return service.list_access(patient)


@router.get("/patients", response_model=list[DoctorPatientOut])
def list_patients(doctor: dict = Depends(DOCTOR_ONLY)):
    """Los pacientes cuya historia clínica puede ver el médico."""
    return service.list_doctor_patients(doctor)


@router.get("/patients/{patient_id}", response_model=ClinicalRecordOut)
def get_record(patient_id: str, user: dict = Depends(RECORD_USERS)):
    """La historia clínica de un paciente."""
    return service.get_record(user, patient_id)
