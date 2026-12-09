from pydantic import BaseModel


class AccessData(BaseModel):
    """A qué médico se autoriza a ver la historia clínica de qué paciente."""

    patient_id: str | None = None
    doctor_id: str | None = None


class DoctorOut(BaseModel):
    """Un médico tratante al que se puede autorizar."""

    id: str
    name: str
    license_number: str | None


class AuthorizedDoctorOut(BaseModel):
    """Un médico que ya puede ver la historia clínica."""

    id: str
    name: str


class PatientAccessOut(BaseModel):
    """Un paciente de la cuenta y los médicos que autorizó."""

    patient_id: str
    patient_name: str
    doctors: list[AuthorizedDoctorOut]


class DoctorPatientOut(BaseModel):
    """Un paciente cuya historia clínica el médico puede ver."""

    id: str
    name: str
    dni: str


class ClinicalRecordOut(BaseModel):
    """La historia clínica de un paciente."""

    patient_id: str
    patient_name: str
    dni: str
    birth_date: str
    clinical_summary: str
