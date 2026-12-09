from app.core.errors import BusinessRuleError


def study_not_found_error() -> BusinessRuleError:
    return BusinessRuleError(
        "No se encontró el estudio.",
        status_code=404,
        code="study_not_found",
    )


def analysis_not_found_error() -> BusinessRuleError:
    return BusinessRuleError(
        "No se encontró el análisis.",
        status_code=404,
        code="analysis_not_found",
    )


def analysis_access_denied_error() -> BusinessRuleError:
    return BusinessRuleError(
        "No tenés permiso para acceder a este análisis.",
        status_code=403,
        code="analysis_access_denied",
    )


def study_not_available_error() -> BusinessRuleError:
    return BusinessRuleError(
        "El estudio no está disponible para ser analizado.",
        status_code=409,
        code="study_not_available",
    )


def raw_data_required_error() -> BusinessRuleError:
    return BusinessRuleError(
        "El estudio no tiene datos crudos disponibles.",
        status_code=409,
        code="raw_data_required",
    )


def invalid_raw_data_error() -> BusinessRuleError:
    return BusinessRuleError(
        "El archivo de datos crudos no es válido.",
        status_code=422,
        code="invalid_raw_data",
    )


def raw_data_not_found_error() -> BusinessRuleError:
    return BusinessRuleError(
        "No se encontraron los datos crudos del estudio.",
        status_code=404,
        code="raw_data_not_found",
    )


def analysis_already_assigned_error() -> BusinessRuleError:
    return BusinessRuleError(
        "El estudio ya tiene un análisis asignado.",
        status_code=409,
        code="analysis_already_assigned",
    )


def analysis_finished_error() -> BusinessRuleError:
    return BusinessRuleError(
        "El análisis ya fue finalizado.",
        status_code=409,
        code="analysis_finished",
    )


def gene_not_allowed_error() -> BusinessRuleError:
    return BusinessRuleError(
        "El gen no pertenece a la lista de genes del estudio.",
        status_code=422,
        code="gene_not_allowed",
    )


def variant_not_found_error() -> BusinessRuleError:
    return BusinessRuleError(
        "No se encontró la variante.",
        status_code=404,
        code="variant_not_found",
    )


def duplicate_variant_error() -> BusinessRuleError:
    return BusinessRuleError(
        "La variante ya fue registrada en este análisis.",
        status_code=409,
        code="duplicate_variant",
    )


def invalid_classification_error() -> BusinessRuleError:
    return BusinessRuleError(
        "La clasificación de la variante no es válida.",
        status_code=422,
        code="invalid_classification",
    )


def concurrent_study_change_error() -> BusinessRuleError:
    return BusinessRuleError(
        "El estado del estudio cambió durante la operación.",
        status_code=409,
        code="concurrent_study_state_change",
    )


def result_not_available_error() -> BusinessRuleError:
    return BusinessRuleError(
        "El resultado del estudio todavía no está disponible.",
        status_code=404,
        code="result_not_available",
    )


def storage_error() -> BusinessRuleError:
    return BusinessRuleError(
        "No se pudo completar la operación sobre el archivo.",
        status_code=502,
        code="bioinformatics_storage_error",
    )


def persistence_error() -> BusinessRuleError:
    return BusinessRuleError(
        "No se pudo completar la operación de bioinformática.",
        status_code=500,
        code="bioinformatics_persistence_error",
    )


def apigen_unavailable_error() -> BusinessRuleError:
    return BusinessRuleError(
        "No se pudo consultar la API de Bioinformática.",
        status_code=502,
        code="apigen_unavailable",
    )


def reanalysis_not_available_error() -> BusinessRuleError:
    return BusinessRuleError(
        "El estudio no está disponible para solicitar un reanálisis.",
        status_code=409,
        code="reanalysis_not_available",
    )


def reanalysis_pathology_not_found_error() -> BusinessRuleError:
    return BusinessRuleError(
        "La patología seleccionada no está disponible.",
        status_code=404,
        code="reanalysis_pathology_not_found",
    )


def reanalysis_already_requested_error() -> BusinessRuleError:
    return BusinessRuleError(
        "Ya existe una solicitud de reanálisis pendiente para este estudio.",
        status_code=409,
        code="reanalysis_already_requested",
    )


def reanalysis_no_new_genes_error() -> BusinessRuleError:
    return BusinessRuleError(
        "No hay genes nuevos para analizar.",
        status_code=409,
        code="reanalysis_no_new_genes",
    )


def reanalysis_pathology_already_associated_error() -> BusinessRuleError:
    return BusinessRuleError(
        "La patología seleccionada ya está asociada al estudio.",
        status_code=409,
        code="reanalysis_pathology_already_associated",
    )


def analyzed_gene_history_not_found_error() -> BusinessRuleError:
    return BusinessRuleError(
        "No se encontró el historial de genes analizados.",
        status_code=409,
        code="analyzed_gene_history_not_found",
    )
