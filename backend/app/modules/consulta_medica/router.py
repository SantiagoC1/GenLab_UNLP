from fastapi import APIRouter, Depends

from app.core.enums import Rol
from app.core.security import require_role
from app.core.validation import raise_if_invalid
from app.modules.consulta_medica import service
from app.modules.consulta_medica.schemas import (
    AverageTimeOut,
    GeneSearchOut,
    PatientCreatedOut,
    PatientData,
    PatientOut,
    StateChangeOut,
    StudyCreatedOut,
    StudyData,
    StudyGenesOut,
    StudyListItemOut,
    SymptomSearchOut,
)
from app.modules.consulta_medica.validate import (
    validate_dni_search,
    validate_gene_search,
    validate_patient,
    validate_study,
    validate_study_genes_query,
    validate_symptom_search,
)

router = APIRouter(prefix="/consulta_medica", tags=["consulta_medica"])

SYMPTOM_USERS = require_role(Rol.MEDICO_TRATANTE, Rol.GERENTE_MEDICO)
DOCTOR_ONLY = require_role(Rol.MEDICO_TRATANTE)
PATIENT_ONLY = require_role(Rol.PACIENTE)
TIMES_USERS = require_role(Rol.ADMINISTRATIVO_LABORATORIO, Rol.GERENTE_MEDICO)
HISTORY_USERS = require_role(Rol.MEDICO_TRATANTE, Rol.PACIENTE, Rol.ADMINISTRATIVO_LABORATORIO)


@router.get("/ping")
def ping() -> dict[str, str]:
    """Prueba de humo del router.

    Se borra cuando todos los módulos tengan endpoints reales.
    """
    return {"modulo": "consulta_medica"}


@router.get("/symptoms", response_model=SymptomSearchOut)
def search_symptoms(
    q: str | None = None, page: str | None = None, _user: dict = Depends(SYMPTOM_USERS)
):
    """Buscador de síntomas con SNOMED.

    `q` y `page` se validan a mano.
    """
    raise_if_invalid(validate_symptom_search(q, page))
    return service.search_symptoms(q, int(page or 1))


@router.get("/patients", response_model=PatientOut)
def find_patient(dni: str | None = None, _doctor: dict = Depends(DOCTOR_ONLY)):
    """Busca al paciente por DNI; si no existe, responde 404."""
    raise_if_invalid(validate_dni_search(dni))
    return service.find_patient(dni)


@router.post("/patients", response_model=PatientCreatedOut, status_code=201)
def create_patient(body: PatientData, doctor: dict = Depends(DOCTOR_ONLY)):
    """Alta del paciente con su cuenta de acceso.

    `model_dump()` convierte el modelo de Pydantic en un diccionario
    común.
    """
    data = body.model_dump()
    raise_if_invalid(validate_patient(data))
    return service.create_patient(data, doctor)


@router.get("/state-times", response_model=list[AverageTimeOut])
def average_state_times(_user: dict = Depends(TIMES_USERS)):
    """Tiempo promedio entre cada par de estados, para el tablero."""
    return service.get_average_times()


@router.get("/studies/gene-search", response_model=GeneSearchOut)
def gene_search(q: str | None = None, _doctor: dict = Depends(DOCTOR_ONLY)):
    """Sugiere genes de Apigen para agregar uno manual al estudio."""
    raise_if_invalid(validate_gene_search(q))
    return service.search_genes(q)


@router.get("/studies/genes", response_model=StudyGenesOut)
def study_genes(
    pathology_ids: str | None = None,
    secondary_findings: str | None = None,
    _doctor: dict = Depends(DOCTOR_ONLY),
):
    """Genes de las patologías elegidas, con o sin hallazgos secundarios.

    `pathology_ids` llega como '1,2' y `secondary_findings` como 'true'
    o 'false'.
    """
    raise_if_invalid(validate_study_genes_query(pathology_ids, secondary_findings))
    ids = [int(part) for part in pathology_ids.split(",")]
    return service.get_study_genes(ids, secondary_findings == "true")


@router.post("/studies", response_model=StudyCreatedOut, status_code=201)
def create_study(body: StudyData, doctor: dict = Depends(DOCTOR_ONLY)):
    """Alta del estudio.

    `model_dump()` convierte el modelo de Pydantic en un diccionario
    común.
    """
    data = body.model_dump()
    raise_if_invalid(validate_study(data))
    return service.create_study(data, doctor)


@router.get("/studies", response_model=list[StudyListItemOut])
def list_doctor_studies(doctor: dict = Depends(DOCTOR_ONLY)):
    """Los estudios que pidió el médico tratante."""
    return service.list_doctor_studies(doctor)


@router.get("/my-studies", response_model=list[StudyListItemOut])
def list_my_studies(patient: dict = Depends(PATIENT_ONLY)):
    """Los estudios del paciente que inició sesión."""
    return service.list_patient_studies(patient)


@router.get("/studies/{study_id}/history", response_model=list[StateChangeOut])
def study_history(study_id: int, user: dict = Depends(HISTORY_USERS)):
    """Los estados por los que pasó el estudio, con fecha y responsable."""
    return service.get_study_history(study_id, user)
