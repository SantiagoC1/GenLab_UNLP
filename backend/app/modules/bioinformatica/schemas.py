from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


VariantClassification = Literal[
    "Patogénica",
    "Probablemente patogénica",
    "Benigna",
    "VUS",
]

VariantCopies = Literal[1, 2]

AnalysisOutcome = Literal[
    "Negativo",
    "ConVariantes",
    "ADNInsuficiente",
]


class RawDataResponse(BaseModel):
    id: int
    study_id: int
    file_path: str
    attached_by: UUID
    created_at: datetime


class StudyGeneResponse(BaseModel):
    gene: str
    origin: Literal[
        "patologia",
        "hallazgo_secundario",
        "manual",
    ]
    analysis_id: int | None = None


class AvailableStudyResponse(BaseModel):
    id: int
    state: str
    pompe_urgent: bool
    secondary_findings: bool
    state_changed_at: datetime
    genes: list[StudyGeneResponse] = Field(
        default_factory=list
    )


class VariantRequest(BaseModel):
    gene: str = Field(min_length=1)
    variant: str = Field(min_length=1)
    classification: VariantClassification | None = None
    copies: VariantCopies = 1


class VariantResponse(BaseModel):
    id: int
    analysis_id: int
    gene: str
    variant: str
    classification: VariantClassification
    copies: VariantCopies = 1


class CatalogVariantResponse(BaseModel):
    variant: str
    gene: str
    hgvs_c: str
    protein: str | None = None
    classification: VariantClassification


class VariantCatalogResponse(BaseModel):
    items: list[CatalogVariantResponse]
    total: int
    limit: int
    offset: int


class AnalysisResponse(BaseModel):
    id: int
    study_id: int
    bioinformatician_id: UUID
    outcome: AnalysisOutcome | None = None
    started_at: datetime
    finished_at: datetime | None = None


class AnalysisDetailResponse(AnalysisResponse):
    genes: list[StudyGeneResponse] = Field(
        default_factory=list
    )
    variants: list[VariantResponse] = Field(
        default_factory=list
    )
    has_raw_data: bool = False
    has_result: bool = False


class CompleteAnalysisRequest(BaseModel):
    outcome: AnalysisOutcome


class ResultResponse(BaseModel):
    analysis_id: int
    study_id: int
    outcome: AnalysisOutcome
    finished_at: datetime
    has_result: bool

class StudyResultResponse(BaseModel):
    study_id: int
    analysis_id: int
    outcome: Literal["Negativo", "ConVariantes"]
    finished_at: datetime
    variants: list[VariantResponse] = Field(
        default_factory=list
    )
    has_result: bool


class StudyResultAvailabilityResponse(BaseModel):
    study_id: int
    has_result: bool

class ReanalysisPathologyResponse(BaseModel):
    code: str
    name: str


class ReanalysisRequest(BaseModel):
    pathology_code: str = Field(min_length=1)


class ReanalysisPreviewResponse(BaseModel):
    study_id: int
    pathology_code: str
    pathology_name: str
    candidate_genes: list[str]
    analyzed_genes: list[str]
    pending_genes: list[str]
    excluded_genes: list[str]
    can_request: bool
    has_pending_request: bool


class ReanalysisResponse(BaseModel):
    id: int
    study_id: int
    original_analysis_id: int
    requested_by: UUID
    pathology_code: str
    pathology_name: str
    candidate_genes: list[str]
    excluded_genes: list[str]
    pending_genes: list[str]
    status: Literal["PendingDefinition"]
    requested_at: datetime
    uses_existing_raw_data: bool = True
    payment_required: bool | None = None