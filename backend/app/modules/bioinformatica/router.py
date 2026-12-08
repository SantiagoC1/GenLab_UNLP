from fastapi import (
    APIRouter,
    Depends,
    File,
    Query,
    Response,
    UploadFile,
    status,
)

from app.core.enums import Rol
from app.core.security import require_role
from app.modules.bioinformatica.schemas import (
    AnalysisDetailResponse,
    AnalysisResponse,
    AvailableStudyResponse,
    CompleteAnalysisRequest,
    RawDataResponse,
    ResultResponse,
    VariantCatalogResponse,
    VariantRequest,
    VariantResponse,
)
from app.modules.bioinformatica.service import (
    BioinformaticsService,
    get_service,
)
from app.modules.turnos.router import (
    obtener_servicio as get_appointments_service,
)
from app.modules.turnos.servicio import TurnosServicio
from app.modules.bioinformatica.schemas import (
    StudyResultAvailabilityResponse,
    StudyResultResponse,
)

from app.modules.bioinformatica.schemas import (
    ReanalysisPathologyResponse,
    ReanalysisPreviewResponse,
    ReanalysisRequest,
    ReanalysisResponse,
)

router = APIRouter(
    prefix="/bioinformatica",
    tags=["bioinformatica"],
)

LAB_ADMIN_ONLY = require_role(
    Rol.ADMINISTRATIVO_LABORATORIO
)

BIOINFORMATICIAN_ONLY = require_role(
    Rol.BIOINFORMATICO
)

PHYSICIAN_ONLY = require_role(Rol.MEDICO_TRATANTE)
PATIENT_ONLY = require_role(Rol.PACIENTE)


@router.get("/ping")
def ping() -> dict[str, str]:
    return {"modulo": "bioinformatica"}


# ============================================================
# RAW DATA MANAGEMENT
# ============================================================


@router.get(
    "/studies/in-transit",
    response_model=list[AvailableStudyResponse],
)
def list_studies_in_transit(
    user: dict = Depends(LAB_ADMIN_ONLY),
    service: BioinformaticsService = Depends(get_service),
):
    return service.list_studies_in_transit()


@router.post(
    "/studies/{study_id}/raw-data",
    response_model=RawDataResponse,
    status_code=status.HTTP_201_CREATED,
)
def attach_raw_data(
    study_id: int,
    file: UploadFile = File(...),
    user: dict = Depends(LAB_ADMIN_ONLY),
    service: BioinformaticsService = Depends(get_service),
):
    content = file.file.read()

    return service.attach_raw_data(
        study_id,
        str(user["id"]),
        content,
    )


# ============================================================
# AVAILABLE STUDIES
# ============================================================


@router.get(
    "/studies/available",
    response_model=list[AvailableStudyResponse],
)
def list_available_studies(
    user: dict = Depends(BIOINFORMATICIAN_ONLY),
    service: BioinformaticsService = Depends(get_service),
):
    return service.list_available_studies()


@router.post(
    "/studies/{study_id}/assign",
    response_model=AnalysisResponse,
    status_code=status.HTTP_201_CREATED,
)
def assign_analysis(
    study_id: int,
    user: dict = Depends(BIOINFORMATICIAN_ONLY),
    service: BioinformaticsService = Depends(get_service),
):
    return service.assign_analysis(
        study_id,
        str(user["id"]),
    )


# ============================================================
# ASSIGNED ANALYSES
# ============================================================


@router.get(
    "/analyses",
    response_model=list[AnalysisResponse],
)
def list_assigned_analyses(
    user: dict = Depends(BIOINFORMATICIAN_ONLY),
    service: BioinformaticsService = Depends(get_service),
):
    return service.list_assigned_analyses(
        str(user["id"])
    )


@router.get(
    "/analyses/{analysis_id}",
    response_model=AnalysisDetailResponse,
)
def get_analysis_detail(
    analysis_id: int,
    user: dict = Depends(BIOINFORMATICIAN_ONLY),
    service: BioinformaticsService = Depends(get_service),
):
    return service.get_analysis_detail(
        analysis_id,
        str(user["id"]),
    )


@router.get(
    "/analyses/{analysis_id}/raw-data",
)
def download_raw_data(
    analysis_id: int,
    user: dict = Depends(BIOINFORMATICIAN_ONLY),
    service: BioinformaticsService = Depends(get_service),
):
    content = service.download_raw_data(
        analysis_id,
        str(user["id"]),
    )

    return Response(
        content=content,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": (
                f'attachment; filename="'
                f'analysis-{analysis_id}-raw-data.bin"'
            ),
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


# ============================================================
# VARIANT MANAGEMENT
# ============================================================

@router.get(
    "/analyses/{analysis_id}/variant-catalog",
    response_model=VariantCatalogResponse,
)
def get_variant_catalog(
    analysis_id: int,
    gene: str = Query(..., min_length=1),
    search: str = Query(default="", max_length=200),
    limit: int = Query(default=50, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    user: dict = Depends(BIOINFORMATICIAN_ONLY),
    service: BioinformaticsService = Depends(get_service),
):
    return service.get_variant_catalog(
        analysis_id=analysis_id,
        user_id=str(user["id"]),
        gene=gene,
        search=search,
        limit=limit,
        offset=offset,
    )

@router.post(
    "/analyses/{analysis_id}/variants",
    response_model=VariantResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_variant(
    analysis_id: int,
    request: VariantRequest,
    user: dict = Depends(BIOINFORMATICIAN_ONLY),
    service: BioinformaticsService = Depends(get_service),
):
    return service.register_variant(
        analysis_id,
        str(user["id"]),
        request,
    )


@router.delete(
    "/analyses/{analysis_id}/variants/{variant_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_variant(
    analysis_id: int,
    variant_id: int,
    user: dict = Depends(BIOINFORMATICIAN_ONLY),
    service: BioinformaticsService = Depends(get_service),
):
    service.remove_variant(
        analysis_id,
        variant_id,
        str(user["id"]),
    )

    return Response(
        status_code=status.HTTP_204_NO_CONTENT
    )

@router.post(
    "/analyses/{analysis_id}/complete",
    response_model=ResultResponse,
)
def complete_analysis(
    analysis_id: int,
    request: CompleteAnalysisRequest,
    user: dict = Depends(BIOINFORMATICIAN_ONLY),
    service: BioinformaticsService = Depends(get_service),
    appointments_service: TurnosServicio = Depends(
        get_appointments_service
    ),
):
    return service.complete_analysis(
        analysis_id=analysis_id,
        user_id=str(user["id"]),
        request=request,
        appointments_service=appointments_service,
    )

def _build_result_pdf_response(
    study_id: int,
    content: bytes,
) -> Response:
    return Response(
        content=content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f'attachment; filename="'
                f'GenLab-result-{study_id}.pdf"'
            ),
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )

@router.get(
    "/physician/studies/{study_id}/result",
    response_model=StudyResultResponse,
)
def get_physician_result(
    study_id: int,
    user: dict = Depends(PHYSICIAN_ONLY),
    service: BioinformaticsService = Depends(get_service),
):
    return service.get_physician_result(
        study_id=study_id,
        user_id=str(user["id"]),
    )

@router.get(
    "/physician/studies/{study_id}/result/pdf",
)
def download_physician_result(
    study_id: int,
    user: dict = Depends(PHYSICIAN_ONLY),
    service: BioinformaticsService = Depends(get_service),
):
    content = service.download_physician_result(
        study_id=study_id,
        user_id=str(user["id"]),
    )

    return _build_result_pdf_response(
        study_id,
        content,
    )

@router.get(
    "/patient/studies/{study_id}/result",
    response_model=StudyResultAvailabilityResponse,
)
def get_patient_result_availability(
    study_id: int,
    user: dict = Depends(PATIENT_ONLY),
    service: BioinformaticsService = Depends(get_service),
):
    return service.get_patient_result_availability(
        study_id=study_id,
        user_id=str(user["id"]),
    )

@router.get(
    "/patient/studies/{study_id}/result/pdf",
)
def download_patient_result(
    study_id: int,
    user: dict = Depends(PATIENT_ONLY),
    service: BioinformaticsService = Depends(get_service),
):
    content = service.download_patient_result(
        study_id=study_id,
        user_id=str(user["id"]),
    )

    return _build_result_pdf_response(
        study_id,
        content,
    )

@router.get(
    "/physician/reanalysis/pathologies",
    response_model=list[ReanalysisPathologyResponse],
)
def list_reanalysis_pathologies(
    user: dict = Depends(PHYSICIAN_ONLY),
    service: BioinformaticsService = Depends(get_service),
):
    return service.list_reanalysis_pathologies()

@router.post(
    "/physician/studies/{study_id}/reanalysis/preview",
    response_model=ReanalysisPreviewResponse,
)
def preview_reanalysis(
    study_id: int,
    request: ReanalysisRequest,
    user: dict = Depends(PHYSICIAN_ONLY),
    service: BioinformaticsService = Depends(get_service),
):
    return service.preview_reanalysis(
        study_id=study_id,
        user_id=str(user["id"]),
        pathology_code=request.pathology_code,
    )

@router.post(
    "/physician/studies/{study_id}/reanalysis",
    response_model=ReanalysisResponse,
    status_code=status.HTTP_201_CREATED,
)
def request_reanalysis(
    study_id: int,
    request: ReanalysisRequest,
    user: dict = Depends(PHYSICIAN_ONLY),
    service: BioinformaticsService = Depends(get_service),
):
    return service.request_reanalysis(
        study_id=study_id,
        user_id=str(user["id"]),
        request=request,
    )

@router.get(
    "/physician/studies/{study_id}/reanalysis",
    response_model=ReanalysisResponse | None,
)
def get_reanalysis_request(
    study_id: int,
    user: dict = Depends(PHYSICIAN_ONLY),
    service: BioinformaticsService = Depends(get_service),
):
    return service.get_reanalysis_request(
        study_id=study_id,
        user_id=str(user["id"]),
    )