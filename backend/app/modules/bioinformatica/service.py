import logging
from datetime import datetime, timezone

from app.core.errors import BusinessRuleError
from app.integrations.apigen import (
    ApigenIntegrationError,
    ApigenIntegracion,
    obtener_apigen,
)
from app.modules.bioinformatica import errors
from app.modules.bioinformatica.repository import (
    ANALYSIS_STATE,
    AVAILABLE_STATE,
    IN_TRANSIT_STATE,
    BioinformaticsRepository,
    get_repository,
)
from app.modules.bioinformatica.schemas import (
    AnalysisDetailResponse,
    AnalysisResponse,
    AvailableStudyResponse,
    CatalogVariantResponse,
    CompleteAnalysisRequest,
    RawDataResponse,
    ResultResponse,
    VariantCatalogResponse,
    VariantRequest,
    VariantResponse,
)
from app.modules.bioinformatica.report import (
    generate_analysis_report,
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

from app.modules.bioinformatica.repository import RESULT_STATE
from app.modules.bioinformatica.notifications import (
    notify_raw_data_available,
    notify_analysis_result_available,
)

logger = logging.getLogger(__name__)


CLASSIFICATION_MAP = {
    "patogenica": "Patogénica",
    "probablemente_patogenica": "Probablemente patogénica",
    "benigna": "Benigna",
    "vus": "VUS",
}


class BioinformaticsService:

    def __init__(
        self,
        repository: BioinformaticsRepository,
        apigen: ApigenIntegracion | None = None,
    ):
        self.repository = repository
        self.apigen = (
            apigen if apigen is not None
            else obtener_apigen()
        )

    # ========================================================
    # INTERNAL VALIDATIONS
    # ========================================================

    def _get_study(self, study_id: int) -> dict:
        study = self.repository.get_study(study_id)

        if study is None:
            raise errors.study_not_found_error()

        return study

    def _get_owned_analysis(
        self,
        analysis_id: int,
        user_id: str,
        require_open: bool = False,
    ) -> dict:
        analysis = self.repository.get_analysis(
            analysis_id
        )

        if analysis is None:
            raise errors.analysis_not_found_error()

        if str(analysis["bioinformatician_id"]) != str(user_id):
            raise errors.analysis_access_denied_error()

        if require_open:
            if analysis["finished_at"] is not None:
                raise errors.analysis_finished_error()

            study = self._get_study(
                analysis["study_id"]
            )

            if study["state"] != ANALYSIS_STATE:
                raise errors.study_not_available_error()

        return analysis

    def _parse_datetime(self, value: str) -> datetime:
        return datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )

    def _get_current_raw_data(
        self,
        study_id: int,
    ) -> dict:
        raw_data = self.repository.get_latest_raw_data(
            study_id
        )

        if raw_data is None:
            raise errors.raw_data_required_error()

        resampling = self.repository.get_latest_resampling(
            study_id
        )

        if resampling is not None:
            raw_data_created_at = self._parse_datetime(
                raw_data["created_at"]
            )

            resampling_created_at = self._parse_datetime(
                resampling["created_at"]
            )

            if (
                raw_data_created_at
                <= resampling_created_at
            ):
                raise errors.raw_data_required_error()

            if resampling["resolved_at"] is None:
                raise errors.raw_data_required_error()

        return raw_data

    def _build_study_response(
        self,
        study: dict,
    ) -> AvailableStudyResponse:
        genes = self.repository.get_study_genes(
            study["id"]
        )

        return AvailableStudyResponse(
            **study,
            genes=genes,
        )

    def _execute_operation(
        self,
        operation,
        *args,
        **kwargs,
    ):
        try:
            return operation(*args, **kwargs)

        except BusinessRuleError:
            raise

        except Exception as exc:
            logger.error(
                "Bioinformatics persistence operation failed: %s",
                operation.__name__,
            )

            raise errors.persistence_error() from exc

    # ========================================================
    # STUDIES
    # ========================================================

    def list_studies_in_transit(
        self,
    ) -> list[AvailableStudyResponse]:
        studies = self.repository.list_studies_in_transit()

        return [
            self._build_study_response(study)
            for study in studies
        ]

    def list_available_studies(
        self,
    ) -> list[AvailableStudyResponse]:
        studies = self.repository.list_available_studies()

        available_studies = []

        for study in studies:
            try:
                self._get_current_raw_data(
                    study["id"]
                )

            except BusinessRuleError:
                continue

            available_studies.append(
                self._build_study_response(study)
            )

        return available_studies

    # ========================================================
    # RAW DATA
    # ========================================================

    def attach_raw_data(
        self,
        study_id: int,
        user_id: str,
        content: bytes,
    ) -> RawDataResponse:
        study = self._get_study(study_id)

        if study["state"] != IN_TRANSIT_STATE:
            raise errors.study_not_available_error()

        if not content:
            raise errors.invalid_raw_data_error()

        try:
            file_path = self.repository.upload_raw_data(
                study_id,
                content,
            )

        except Exception as exc:
            logger.error(
                "Raw data upload failed for study %s",
                study_id,
            )

            raise errors.storage_error() from exc

        try:
            result = self.repository.attach_raw_data(
                study_id,
                file_path,
                user_id,
            )

        except Exception as exc:
            logger.error(
                "Raw data attachment could not be confirmed "
                "for study %s",
                study_id,
            )

            # Preserve the uploaded file when the database
            # transaction outcome cannot be confirmed.
            raise errors.persistence_error() from exc

        response = RawDataResponse(
            **result["raw_data"]
        )

        try:
            notified = notify_raw_data_available(
                study_id=study_id,
                raw_data_id=response.id,
            )

            if not notified:
                logger.warning(
                    "Raw data %s was attached successfully "
                    "but some notifications could not "
                    "be confirmed",
                    response.id,
                )

        except Exception:
            logger.exception(
                "Unexpected notification failure "
                "after attaching raw data %s",
                response.id,
            )

        return response

    def download_raw_data(
        self,
        analysis_id: int,
        user_id: str,
    ) -> bytes:
        analysis = self._get_owned_analysis(
            analysis_id,
            user_id,
            require_open=True,
        )

        raw_data = self._get_current_raw_data(
            analysis["study_id"]
        )

        try:
            return self.repository.download_raw_data(
                raw_data["file_path"]
            )

        except Exception as exc:
            raise errors.storage_error() from exc

    # ========================================================
    # ANALYSES
    # ========================================================

    def assign_analysis(
        self,
        study_id: int,
        user_id: str,
    ) -> AnalysisResponse:
        study = self._get_study(study_id)

        if study["state"] != AVAILABLE_STATE:
            raise errors.study_not_available_error()

        self._get_current_raw_data(study_id)

        existing_analysis = (
            self.repository.get_open_analysis(study_id)
        )

        if existing_analysis is not None:
            raise errors.analysis_already_assigned_error()

        result = self._execute_operation(
            self.repository.assign_analysis,
            study_id,
            user_id,
        )

        return AnalysisResponse(
            **result["analysis"]
        )

    def list_assigned_analyses(
        self,
        user_id: str,
    ) -> list[AnalysisResponse]:
        analyses = self.repository.list_assigned_analyses(
            user_id
        )

        active_analyses = []

        for analysis in analyses:
            study = self.repository.get_study(
                analysis["study_id"]
            )

            if (
                study is not None
                and study["state"] == ANALYSIS_STATE
            ):
                active_analyses.append(
                    AnalysisResponse(**analysis)
                )

        return active_analyses

    def get_analysis_detail(
        self,
        analysis_id: int,
        user_id: str,
    ) -> AnalysisDetailResponse:
        analysis = self._get_owned_analysis(
            analysis_id,
            user_id,
        )

        study_id = analysis["study_id"]

        genes = self.repository.get_study_genes(
            study_id
        )

        variants = self.repository.list_variants(
            analysis_id
        )

        has_raw_data = True

        try:
            self._get_current_raw_data(study_id)

        except BusinessRuleError:
            has_raw_data = False

        return AnalysisDetailResponse(
            **analysis,
            genes=genes,
            variants=variants,
            has_raw_data=has_raw_data,
            has_result=bool(
                analysis.get("result_pdf_path")
            ),
        )

    # ========================================================
    # VARIANTS
    # ========================================================
    def _normalize_classification(
        self,
        classification: str,
    ) -> str:
        normalized = classification.strip().casefold()

        if normalized in CLASSIFICATION_MAP:
            return CLASSIFICATION_MAP[normalized]

        for value in CLASSIFICATION_MAP.values():
            if normalized == value.casefold():
                return value

        raise BusinessRuleError(
            "APIGen devolvió una clasificación desconocida.",
            status_code=502,
            code="invalid_apigen_classification",
        )


    def _search_apigen_variants(
        self,
        gene: str,
        search: str = "",
        limit: int = 50,
        offset: int = 0,
    ) -> dict:
        try:
            return self.apigen.buscar_variantes(
                gene=gene,
                search=search,
                limit=limit,
                offset=offset,
            )

        except ApigenIntegrationError as exc:
            raise BusinessRuleError(
                "No se pudo consultar el catálogo de APIGen.",
                status_code=(
                    400 if exc.status_code == 400 else 503
                ),
                code="apigen_catalog_error",
            ) from exc


    def _validate_analysis_gene(
        self,
        analysis: dict,
        gene: str,
    ) -> str:
        normalized_gene = gene.strip().upper()

        genes = self.repository.get_study_genes(
            analysis["study_id"]
        )

        allowed_genes = {
            item["gene"]
            for item in genes
        }

        if normalized_gene not in allowed_genes:
            raise errors.gene_not_allowed_error()

        return normalized_gene


    def get_variant_catalog(
        self,
        analysis_id: int,
        user_id: str,
        gene: str,
        search: str = "",
        limit: int = 50,
        offset: int = 0,
    ) -> VariantCatalogResponse:
        analysis = self._get_owned_analysis(
            analysis_id,
            user_id,
            require_open=True,
        )

        gene = self._validate_analysis_gene(
            analysis,
            gene,
        )

        page = self._search_apigen_variants(
            gene=gene,
            search=search,
            limit=limit,
            offset=offset,
        )

        items = []

        for row in page["items"]:
            items.append(
                CatalogVariantResponse(
                    variant=row["variante"],
                    gene=gene,
                    hgvs_c=row.get(
                        "hgvs_c",
                        row["variante"].split(":", 1)[-1],
                    ),
                    protein=row.get("proteina"),
                    classification=(
                        self._normalize_classification(
                            row["clasificacion"]
                        )
                    ),
                )
            )

        return VariantCatalogResponse(
            items=items,
            total=page["total"],
            limit=page["limit"],
            offset=page["offset"],
        )


    def _find_catalog_variant(
        self,
        gene: str,
        variant: str,
    ) -> dict:
        if not variant.startswith(f"{gene}:"):
            raise BusinessRuleError(
                "La variante no corresponde al gen seleccionado.",
                status_code=422,
                code="invalid_variant_gene",
            )

        search = variant.split(":", 1)[1]
        offset = 0
        limit = 50

        while True:
            page = self._search_apigen_variants(
                gene=gene,
                search=search,
                limit=limit,
                offset=offset,
            )

            items = page["items"]

            for item in items:
                if item["variante"] == variant:
                    return item

            offset += len(items)

            if not items or offset >= page["total"]:
                break

        raise BusinessRuleError(
            "La variante no existe en el catálogo de APIGen.",
            status_code=422,
            code="variant_not_in_catalog",
        )
    def register_variant(
        self,
        analysis_id: int,
        user_id: str,
        request: VariantRequest,
    ) -> VariantResponse:
        analysis = self._get_owned_analysis(
            analysis_id,
            user_id,
            require_open=True,
        )

        gene = self._validate_analysis_gene(
            analysis,
            request.gene,
        )

        variant = request.variant.strip()

        if not variant:
            raise BusinessRuleError(
                "La variante no puede estar vacía.",
                status_code=422,
                code="invalid_variant",
            )

        existing_variants = (
            self.repository.list_variants(analysis_id)
        )

        if any(
            item["gene"] == gene
            and item["variant"] == variant
            for item in existing_variants
        ):
            raise errors.duplicate_variant_error()

        catalog_variant = self._find_catalog_variant(
            gene,
            variant,
        )

        classification = self._normalize_classification(
            catalog_variant["clasificacion"]
        )

        if (
            request.classification is not None
            and request.classification != classification
        ):
            raise BusinessRuleError(
                "La clasificación no coincide con APIGen.",
                status_code=422,
                code="variant_classification_mismatch",
            )

        result = self._execute_operation(
            self.repository.register_variant,
            analysis_id,
            user_id,
            gene,
            variant,
            classification,
            request.copies,
        )

        return VariantResponse(**result)

    def remove_variant(
        self,
        analysis_id: int,
        variant_id: int,
        user_id: str,
    ) -> None:
        self._get_owned_analysis(
            analysis_id,
            user_id,
            require_open=True,
        )

        variants = self.repository.list_variants(
            analysis_id
        )

        if not any(
            item["id"] == variant_id
            for item in variants
        ):
            raise errors.variant_not_found_error()

        self._execute_operation(
            self.repository.remove_variant,
            analysis_id,
            variant_id,
            user_id,
        )
    def _build_variant_snapshot(
        self,
        variants: list[dict],
    ) -> list[dict]:
        return [
            {
                "id": item["id"],
                "gene": item["gene"],
                "variant": item["variant"],
                "classification": item["classification"],
                "copies": item["copies"],
            }
            for item in sorted(
                variants,
                key=lambda item: item["id"],
            )
        ]
    def _build_apigen_variant_ids(
        self,
        variants: list[dict],
    ) -> list[str]:
        variant_ids = []

        for item in variants:
            copies = item["copies"]

            if copies not in (1, 2):
                raise BusinessRuleError(
                    "La cantidad de copias de la variante "
                    "no es válida.",
                    status_code=422,
                    code="invalid_variant_copies",
                )

            variant_ids.extend(
                [item["variant"]] * copies
            )

        return variant_ids
    def _evaluate_diagnoses(
        self,
        pathologies: list[dict],
        variant_ids: list[str],
    ) -> list[dict]:
        diagnoses = []

        for pathology in pathologies:
            try:
                result = self.apigen.resultado_diagnostico(
                    pathology["code"],
                    variant_ids,
                )

            except ApigenIntegrationError as exc:
                raise BusinessRuleError(
                    "No se pudo obtener el resultado "
                    "diagnóstico desde APIGen.",
                    status_code=503,
                    code="apigen_diagnosis_error",
                ) from exc

            if result not in (
                "positivo",
                "portador",
                "negativo",
            ):
                raise BusinessRuleError(
                    "APIGen devolvió un resultado "
                    "diagnóstico desconocido.",
                    status_code=502,
                    code="invalid_apigen_diagnosis",
                )

            diagnoses.append(
                {
                    "code": pathology["code"],
                    "pathology": pathology["name"],
                    "result": result,
                }
            )

        return diagnoses
    def _evaluate_secondary_findings(
        self,
        study: dict,
        pathologies: list[dict],
        variant_ids: list[str],
    ) -> list[dict]:
        if not study.get("secondary_findings", False):
            return []

        if not variant_ids:
            return []

        excluded_pathologies = [
            item["code"]
            for item in pathologies
        ]

        try:
            return self.apigen.hallazgos_secundarios(
                variant_ids,
                excluded_pathologies,
            )

        except ApigenIntegrationError as exc:
            raise BusinessRuleError(
                "No se pudieron consultar los hallazgos "
                "secundarios mediante APIGen.",
                status_code=503,
                code="apigen_secondary_findings_error",
            ) from exc
    def _get_analysis_pathologies(
        self,
        study_id: int,
    ) -> list[dict]:
        rows = self.repository.get_study_pathologies(
            study_id
        )

        pathologies = []

        for row in rows:
            pathology = row.get("pathologies")

            if not isinstance(pathology, dict):
                raise BusinessRuleError(
                    "No se pudo recuperar una patología "
                    "asociada al estudio.",
                    status_code=409,
                    code="invalid_study_pathology",
                )

            code = pathology.get("code")
            name = pathology.get("name")

            if not code or not code.strip():
                raise BusinessRuleError(
                    "Una patología del estudio no tiene "
                    "un código válido para APIGen.",
                    status_code=409,
                    code="missing_pathology_code",
                )

            if not name or not name.strip():
                raise BusinessRuleError(
                    "Una patología del estudio no tiene "
                    "un nombre válido.",
                    status_code=409,
                    code="missing_pathology_name",
                )

            pathologies.append(
                {
                    "id": pathology["id"],
                    "code": code.strip().upper(),
                    "name": name.strip(),
                }
            )

        return sorted(
            pathologies,
            key=lambda item: item["id"],
        )

    def _get_report_participants(
        self,
        study: dict,
        analysis: dict,
    ) -> tuple[dict, dict, dict]:
        patient = self.repository.get_patient(
            study["patient_id"]
        )

        physician = self.repository.get_user(
            study["requested_by"]
        )

        bioinformatician = self.repository.get_user(
            analysis["bioinformatician_id"]
        )

        if not patient:
            raise BusinessRuleError(
                "No se encontraron los datos del paciente.",
                status_code=409,
                code="report_patient_not_found",
            )

        if not physician:
            raise BusinessRuleError(
                "No se encontraron los datos del médico.",
                status_code=409,
                code="report_physician_not_found",
            )

        if not bioinformatician:
            raise BusinessRuleError(
                "No se encontraron los datos "
                "del bioinformático.",
                status_code=409,
                code="report_bioinformatician_not_found",
            )

        return patient, physician, bioinformatician

    def _generate_result_pdf(
        self,
        study: dict,
        analysis: dict,
        genes: list[dict],
        variants: list[dict],
        diagnoses: list[dict],
        secondary_findings: list[dict],
        outcome: str,
    ) -> bytes:
        (
            patient,
            physician,
            bioinformatician,
        ) = self._get_report_participants(
            study,
            analysis,
        )

        try:
            pdf_content = generate_analysis_report(
                study=study,
                analysis=analysis,
                patient=patient,
                physician=physician,
                bioinformatician=bioinformatician,
                genes=genes,
                variants=variants,
                diagnoses=diagnoses,
                secondary_findings=secondary_findings,
                outcome=outcome,
                generated_at=datetime.now(timezone.utc),
            )

        except Exception as exc:
            logger.exception(
                "Could not generate report for analysis %s",
                analysis["id"],
            )

            raise BusinessRuleError(
                "No se pudo generar el informe de resultados.",
                status_code=500,
                code="result_pdf_generation_error",
            ) from exc

        if not pdf_content.startswith(b"%PDF-"):
            raise BusinessRuleError(
                "El informe generado no es un PDF válido.",
                status_code=500,
                code="invalid_result_pdf",
            )

        return pdf_content

    def complete_analysis(
        self,
        analysis_id: int,
        user_id: str,
        request: CompleteAnalysisRequest,
        appointments_service: TurnosServicio | None = None,
    ) -> ResultResponse:
        analysis = self._get_owned_analysis(
            analysis_id,
            user_id,
            require_open=True,
        )

        study = self._get_study(
            analysis["study_id"]
        )

        self._get_current_raw_data(
            study["id"]
        )

        if request.outcome == "ADNInsuficiente":
            if appointments_service is None:
                raise BusinessRuleError(
                    "El servicio de remuestreo "
                    "no está disponible.",
                    status_code=503,
                    code="resampling_service_unavailable",
                )

            return self._complete_insufficient_dna(
                analysis=analysis,
                user_id=user_id,
                appointments_service=appointments_service,
            )

        variants = self.repository.list_variants(
            analysis_id
        )

        outcome = (
            "ConVariantes"
            if variants
            else "Negativo"
        )

        if request.outcome != outcome:
            raise BusinessRuleError(
                "El resultado seleccionado no coincide "
                "con las variantes registradas.",
                status_code=422,
                code="analysis_outcome_mismatch",
            )

        expected_variants = self._build_variant_snapshot(
            variants
        )

        genes = self.repository.get_study_genes(
            study["id"]
        )

        pathologies = self._get_analysis_pathologies(
            study["id"]
        )

        variant_ids = self._build_apigen_variant_ids(
            variants
        )

        diagnoses = self._evaluate_diagnoses(
            pathologies,
            variant_ids,
        )

        secondary_findings = (
            self._evaluate_secondary_findings(
                study,
                pathologies,
                variant_ids,
            )
        )

        pdf_content = self._generate_result_pdf(
            study=study,
            analysis=analysis,
            genes=genes,
            variants=variants,
            diagnoses=diagnoses,
            secondary_findings=secondary_findings,
            outcome=outcome,
        )

        try:
            pdf_path = self.repository.upload_result(
                study["id"],
                analysis_id,
                pdf_content,
            )

        except Exception as exc:
            logger.exception(
                "Could not upload report for analysis %s",
                analysis_id,
            )

            raise errors.storage_error() from exc

        try:
            result = self.repository.complete_analysis(
                analysis_id,
                user_id,
                pdf_path,
                expected_variants,
            )

        except Exception as exc:
            logger.exception(
                "Could not confirm completion of analysis %s",
                analysis_id,
            )

            try:
                persisted_analysis = (
                    self.repository.get_analysis(
                        analysis_id
                    )
                )

            except Exception:
                logger.exception(
                    "Could not verify persisted analysis %s",
                    analysis_id,
                )

                raise BusinessRuleError(
                    "No se pudo confirmar la finalización "
                    "del análisis. Consultá su estado "
                    "antes de volver a intentarlo.",
                    status_code=503,
                    code="analysis_completion_uncertain",
                ) from exc

            if (
                persisted_analysis
                and persisted_analysis.get("finished_at")
                and persisted_analysis.get("result_pdf_path")
                == pdf_path
            ):
                result = {
                    "analysis": persisted_analysis,
                }

            else:
                logger.warning(
                    "Preserving uploaded report %s after "
                    "an unconfirmed completion attempt",
                    pdf_path,
                )

                raise BusinessRuleError(
                    "No se pudo confirmar la finalización "
                    "del análisis. Consultá su estado "
                    "antes de volver a intentarlo.",
                    status_code=503,
                    code="analysis_completion_uncertain",
                ) from exc

        completed_analysis = result["analysis"]

        response = ResultResponse(
            analysis_id=completed_analysis["id"],
            study_id=completed_analysis["study_id"],
            outcome=completed_analysis["outcome"],
            finished_at=completed_analysis["finished_at"],
            has_result=bool(
                completed_analysis["result_pdf_path"]
            ),
        )

        if response.has_result:
            try:
                notified = notify_analysis_result_available(
                    repository=self.repository,
                    study_id=response.study_id,
                    analysis_id=response.analysis_id,
                )

                if not notified:
                    logger.warning(
                        "Analysis %s was completed successfully "
                        "but some notifications could not "
                        "be confirmed",
                        response.analysis_id,
                    )

            except Exception:
                logger.exception(
                    "Unexpected notification failure "
                    "after completing analysis %s",
                    response.analysis_id,
                )

        return response

    def _get_physician_study(
        self,
        study_id: int,
        user_id: str,
    ) -> dict:
        study = self._get_study(study_id)

        if str(study["requested_by"]) != str(user_id):
            raise errors.study_not_found_error()

        return study

    def _get_patient_study(
        self,
        study_id: int,
        user_id: str,
    ) -> dict:
        study = self._get_study(study_id)

        patient = self.repository.get_patient(
            study["patient_id"]
        )

        if not patient:
            raise errors.study_not_found_error()

        account_user_id = patient.get(
            "account_user_id"
        )

        if (
            account_user_id is None
            or str(account_user_id) != str(user_id)
        ):
            raise errors.study_not_found_error()

        return study

    def _get_available_result(
        self,
        study_id: int,
    ) -> dict:
        analysis = self.repository.get_latest_result(
            study_id
        )

        if not analysis:
            raise errors.result_not_available_error()

        if not analysis.get("finished_at"):
            raise errors.result_not_available_error()

        if analysis.get("outcome") not in (
            "Negativo",
            "ConVariantes",
        ):
            raise errors.result_not_available_error()

        if not analysis.get("result_pdf_path"):
            raise errors.result_not_available_error()

        return analysis

    def get_physician_result(
        self,
        study_id: int,
        user_id: str,
    ) -> StudyResultResponse:
        self._get_physician_study(
            study_id,
            user_id,
        )

        analysis = self._get_available_result(
            study_id
        )

        variants = self.repository.list_variants(
            analysis["id"]
        )

        return StudyResultResponse(
            study_id=study_id,
            analysis_id=analysis["id"],
            outcome=analysis["outcome"],
            finished_at=analysis["finished_at"],
            variants=[
                VariantResponse(**variant)
                for variant in variants
            ],
            has_result=True,
        )

    def get_patient_result_availability(
        self,
        study_id: int,
        user_id: str,
    ) -> StudyResultAvailabilityResponse:
        self._get_patient_study(
            study_id,
            user_id,
        )

        try:
            self._get_available_result(
                study_id
            )

        except BusinessRuleError as exc:
            if exc.code != "result_not_available":
                raise

            return StudyResultAvailabilityResponse(
                study_id=study_id,
                has_result=False,
            )

        return StudyResultAvailabilityResponse(
            study_id=study_id,
            has_result=True,
        )

    def _download_result_pdf(
        self,
        study_id: int,
    ) -> bytes:
        analysis = self._get_available_result(
            study_id
        )

        result_path = analysis["result_pdf_path"]

        expected_prefix = (
            f"studies/{study_id}/"
            f"analyses/{analysis['id']}/"
        )

        if not result_path.startswith(
            expected_prefix
        ):
            logger.error(
                "Invalid result path for analysis %s",
                analysis["id"],
            )

            raise errors.result_not_available_error()

        try:
            content = self.repository.download_result(
                result_path
            )

        except Exception as exc:
            logger.exception(
                "Could not download result for analysis %s",
                analysis["id"],
            )

            raise errors.storage_error() from exc

        if not content.startswith(b"%PDF-"):
            raise errors.storage_error()

        return content

    def download_physician_result(
        self,
        study_id: int,
        user_id: str,
    ) -> bytes:
        self._get_physician_study(
            study_id,
            user_id,
        )

        return self._download_result_pdf(
            study_id
        )

    def download_patient_result(
        self,
        study_id: int,
        user_id: str,
    ) -> bytes:
        self._get_patient_study(
            study_id,
            user_id,
        )

        return self._download_result_pdf(
            study_id
        )

    def _complete_insufficient_dna(
        self,
        analysis: dict,
        user_id: str,
        appointments_service: TurnosServicio,
    ) -> ResultResponse:
        analysis_id = analysis["id"]
        study_id = analysis["study_id"]

        try:
            appointments_service.solicitar_remuestreo_por_adn(
                estudio_id=study_id,
                detalle=None,
                usuario_id=user_id,
                expected_analysis_id=analysis_id,
            )

        except BusinessRuleError:
            raise

        except Exception as exc:
            logger.exception(
                "Could not confirm insufficient DNA completion "
                "for analysis %s",
                analysis_id,
            )

            try:
                persisted_analysis = (
                    self.repository.get_analysis(
                        analysis_id
                    )
                )

            except Exception:
                logger.exception(
                    "Could not verify analysis %s",
                    analysis_id,
                )

                raise BusinessRuleError(
                    "No se pudo confirmar la solicitud "
                    "de remuestreo. Consultá el estado "
                    "del estudio antes de volver a intentarlo.",
                    status_code=503,
                    code="resampling_completion_uncertain",
                ) from exc

            if (
                not persisted_analysis
                or not persisted_analysis.get("finished_at")
                or persisted_analysis.get("outcome")
                != "ADNInsuficiente"
            ):
                raise BusinessRuleError(
                    "No se pudo confirmar la solicitud "
                    "de remuestreo. Consultá el estado "
                    "del estudio antes de volver a intentarlo.",
                    status_code=503,
                    code="resampling_completion_uncertain",
                ) from exc

        completed_analysis = self._execute_operation(
            self.repository.get_analysis,
            analysis_id,
        )

        if (
            not completed_analysis
            or not completed_analysis.get("finished_at")
            or completed_analysis.get("outcome")
            != "ADNInsuficiente"
            or completed_analysis.get("result_pdf_path")
            is not None
        ):
            raise BusinessRuleError(
                "No se pudo verificar el cierre "
                "del análisis por ADN insuficiente.",
                status_code=503,
                code="resampling_completion_uncertain",
            )

        return ResultResponse(
            analysis_id=completed_analysis["id"],
            study_id=completed_analysis["study_id"],
            outcome=completed_analysis["outcome"],
            finished_at=completed_analysis["finished_at"],
            has_result=False,
        )

    def list_reanalysis_pathologies(
        self,
    ) -> list[ReanalysisPathologyResponse]:
        try:
            pathologies = self.apigen.listar_patologias()

        except Exception as exc:
            logger.exception(
                "Could not retrieve APIGen pathologies"
            )

            raise errors.apigen_unavailable_error() from exc

        if not isinstance(pathologies, list):
            raise errors.apigen_unavailable_error()

        normalized_pathologies = {}

        for pathology in pathologies:
            if not isinstance(pathology, dict):
                raise errors.apigen_unavailable_error()

            code = pathology.get("codigo")
            name = pathology.get("nombre")

            if (
                not isinstance(code, str)
                or not code.strip()
                or not isinstance(name, str)
                or not name.strip()
            ):
                raise errors.apigen_unavailable_error()

            code = code.strip().upper()

            normalized_pathologies[code] = (
                ReanalysisPathologyResponse(
                    code=code,
                    name=name.strip(),
                )
            )

        return sorted(
            normalized_pathologies.values(),
            key=lambda pathology: pathology.name.casefold(),
        )

    def _get_reanalysis_pathology(
        self,
        pathology_code: str,
    ) -> ReanalysisPathologyResponse:
        normalized_code = pathology_code.strip().upper()

        pathologies = self.list_reanalysis_pathologies()

        for pathology in pathologies:
            if pathology.code == normalized_code:
                return pathology

        raise errors.reanalysis_pathology_not_found_error()

    def _get_reanalysis_candidate_genes(
        self,
        pathology_code: str,
    ) -> list[str]:
        try:
            genes = self.apigen.genes_por_patologia(
                pathology_code,
                False,
            )

        except Exception as exc:
            logger.exception(
                "Could not retrieve genes for pathology %s",
                pathology_code,
            )

            raise errors.apigen_unavailable_error() from exc

        if not isinstance(genes, list):
            raise errors.apigen_unavailable_error()

        if any(
            not isinstance(gene, str)
            or not gene.strip()
            for gene in genes
        ):
            raise errors.apigen_unavailable_error()

        return sorted(
            {
                gene.strip().upper()
                for gene in genes
            }
        )

    def _validate_reanalysis_study(
        self,
        study_id: int,
        user_id: str,
    ) -> dict:
        study = self._get_physician_study(
            study_id,
            user_id,
        )

        if study["state"] != RESULT_STATE:
            raise errors.reanalysis_not_available_error()

        self._get_available_result(
            study_id
        )

        self._get_current_raw_data(
            study_id
        )

        open_analysis = self.repository.get_open_analysis(
            study_id
        )

        if open_analysis is not None:
            raise errors.reanalysis_not_available_error()

        return study

    def preview_reanalysis(
        self,
        study_id: int,
        user_id: str,
        pathology_code: str,
    ) -> ReanalysisPreviewResponse:
        self._validate_reanalysis_study(
            study_id,
            user_id,
        )

        pathology = self._get_reanalysis_pathology(
            pathology_code
        )

        associated_pathologies = (
            self._get_analysis_pathologies(
                study_id
            )
        )

        associated_codes = {
            item["code"]
            for item in associated_pathologies
        }

        if pathology.code in associated_codes:
            raise (
                errors.reanalysis_pathology_already_associated_error()
            )

        candidate_genes = set(
            self._get_reanalysis_candidate_genes(
                pathology.code
            )
        )

        analyzed_genes = set(
            self.repository.get_analyzed_genes(
                study_id
            )
        )

        if not analyzed_genes:
            raise (
                errors.analyzed_gene_history_not_found_error()
            )

        pending_genes = sorted(
            candidate_genes - analyzed_genes
        )

        excluded_genes = sorted(
            candidate_genes & analyzed_genes
        )

        existing_request = (
            self.repository.get_pending_reanalysis(
                study_id
            )
        )

        has_pending_request = (
            existing_request is not None
        )

        return ReanalysisPreviewResponse(
            study_id=study_id,
            pathology_code=pathology.code,
            pathology_name=pathology.name,
            candidate_genes=sorted(candidate_genes),
            analyzed_genes=sorted(analyzed_genes),
            pending_genes=pending_genes,
            excluded_genes=excluded_genes,
            can_request=(
                bool(pending_genes)
                and not has_pending_request
            ),
            has_pending_request=has_pending_request,
        )
    def request_reanalysis(
        self,
        study_id: int,
        user_id: str,
        request: ReanalysisRequest,
    ) -> ReanalysisResponse:
        preview = self.preview_reanalysis(
            study_id=study_id,
            user_id=user_id,
            pathology_code=request.pathology_code,
        )

        if preview.has_pending_request:
            raise errors.reanalysis_already_requested_error()

        if not preview.pending_genes:
            raise errors.reanalysis_no_new_genes_error()

        try:
            result = self.repository.request_reanalysis(
                study_id=study_id,
                user_id=user_id,
                pathology_code=preview.pathology_code,
                pathology_name=preview.pathology_name,
                candidate_genes=preview.candidate_genes,
            )

        except BusinessRuleError:
            raise

        except Exception as exc:
            error_message = str(exc).lower()

            error_mapping = {
                "study not found":
                    errors.study_not_found_error,

                "study result is not available":
                    errors.reanalysis_not_available_error,

                "completed analysis not found":
                    errors.reanalysis_not_available_error,

                "study has an open analysis":
                    errors.reanalysis_not_available_error,

                "current raw data not found":
                    errors.raw_data_required_error,

                "pathology already associated with study":
                    errors.reanalysis_pathology_already_associated_error,

                "study already has a pending reanalysis":
                    errors.reanalysis_already_requested_error,

                "analyzed gene history not found":
                    errors.analyzed_gene_history_not_found_error,

                "no new genes to analyze":
                    errors.reanalysis_no_new_genes_error,

                "pathology does not have associated genes":
                    errors.reanalysis_no_new_genes_error,
            }

            for message, error_factory in error_mapping.items():
                if message in error_message:
                    raise error_factory() from exc

            logger.exception(
                "Could not confirm reanalysis request "
                "for study %s",
                study_id,
            )

            raise BusinessRuleError(
                "No se pudo confirmar la solicitud de reanálisis. "
                "Consultá las solicitudes existentes antes "
                "de volver a intentarlo.",
                status_code=503,
                code="reanalysis_request_uncertain",
            ) from exc

        return ReanalysisResponse(
            **result
        )

    def get_reanalysis_request(
        self,
        study_id: int,
        user_id: str,
    ) -> ReanalysisResponse | None:
        self._get_physician_study(
            study_id,
            user_id,
        )

        request = self.repository.get_pending_reanalysis(
            study_id
        )

        if request is None:
            return None

        return ReanalysisResponse(
            **request
        )



def get_service() -> BioinformaticsService:
    return BioinformaticsService(
        get_repository()
    )