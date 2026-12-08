from copy import deepcopy
from unittest.mock import Mock

import pytest

from app.core.enums import Rol
from app.core.errors import BusinessRuleError
from app.main import app
from app.modules.bioinformatica.repository import (
    BioinformaticsRepository,
    RESULT_STATE,
)
from app.modules.bioinformatica.schemas import (
    ReanalysisRequest,
)
from app.modules.bioinformatica.service import (
    BioinformaticsService,
    get_service,
)


STUDY_ID = 100
ANALYSIS_ID = 200
PHYSICIAN_ID = "11111111-1111-4111-8111-111111111111"
OTHER_PHYSICIAN_ID = "22222222-2222-4222-8222-222222222222"
TIMESTAMP = "2026-12-01T12:00:00+00:00"

BASE_PATH = "/bioinformatica/physician"
REANALYSIS_PATH = (
    f"{BASE_PATH}/studies/{STUDY_ID}/reanalysis"
)


@pytest.fixture
def repository():
    repository = Mock(spec=BioinformaticsRepository)

    repository.get_study.return_value = {
        "id": STUDY_ID,
        "requested_by": PHYSICIAN_ID,
        "state": RESULT_STATE,
    }

    repository.get_latest_result.return_value = {
        "id": ANALYSIS_ID,
        "study_id": STUDY_ID,
        "outcome": "ConVariantes",
        "finished_at": TIMESTAMP,
        "result_pdf_path": (
            f"studies/{STUDY_ID}/analyses/"
            f"{ANALYSIS_ID}/result.pdf"
        ),
    }

    repository.get_latest_raw_data.return_value = {
        "id": 300,
        "study_id": STUDY_ID,
        "created_at": TIMESTAMP,
        "file_path": f"studies/{STUDY_ID}/raw-data",
    }

    repository.get_latest_resampling.return_value = None
    repository.get_open_analysis.return_value = None

    repository.get_study_pathologies.return_value = [
        {
            "pathologies": {
                "id": 1,
                "code": "FABRY",
                "name": "Enfermedad de Fabry",
            }
        }
    ]

    repository.get_analyzed_genes.return_value = [
        "GLA",
        "GAA",
    ]

    repository.get_pending_reanalysis.return_value = None

    return repository


@pytest.fixture
def apigen():
    apigen = Mock()

    apigen.listar_patologias.return_value = [
        {
            "codigo": "FABRY",
            "nombre": "Enfermedad de Fabry",
        },
        {
            "codigo": "TEST",
            "nombre": "Patología de prueba",
        },
    ]

    apigen.genes_por_patologia.return_value = [
        "GLA",
        "BRCA2",
        "BRCA1",
    ]

    return apigen


@pytest.fixture
def service(repository, apigen):
    return BioinformaticsService(
        repository=repository,
        apigen=apigen,
    )


@pytest.fixture
def stored_request():
    return {
        "id": 400,
        "study_id": STUDY_ID,
        "original_analysis_id": ANALYSIS_ID,
        "requested_by": PHYSICIAN_ID,
        "pathology_code": "TEST",
        "pathology_name": "Patología de prueba",
        "candidate_genes": [
            "BRCA1",
            "BRCA2",
            "GLA",
        ],
        "excluded_genes": ["GLA"],
        "pending_genes": ["BRCA1", "BRCA2"],
        "status": "PendingDefinition",
        "requested_at": TIMESTAMP,
    }


@pytest.fixture
def api_service(service):
    previous_overrides = dict(
        app.dependency_overrides
    )

    app.dependency_overrides[get_service] = (
        lambda: service
    )

    yield service

    app.dependency_overrides.clear()
    app.dependency_overrides.update(
        previous_overrides
    )


def assert_business_error(
    exception,
    expected_code,
    expected_status,
):
    assert exception.value.code == expected_code
    assert exception.value.status_code == expected_status


# ============================================================
# PATHOLOGY CATALOG
# ============================================================


def test_lists_reanalysis_pathologies(service):
    result = service.list_reanalysis_pathologies()

    assert len(result) == 2

    assert {item.code for item in result} == {
        "FABRY",
        "TEST",
    }


def test_normalizes_and_deduplicates_pathologies(
    service,
    apigen,
):
    apigen.listar_patologias.return_value = [
        {
            "codigo": " test ",
            "nombre": " Patología de prueba ",
        },
        {
            "codigo": "TEST",
            "nombre": "Patología de prueba",
        },
    ]

    result = service.list_reanalysis_pathologies()

    assert len(result) == 1
    assert result[0].code == "TEST"
    assert result[0].name == "Patología de prueba"


@pytest.mark.parametrize(
    "invalid_response",
    [
        None,
        {},
        ["TEST"],
        [{"codigo": "", "nombre": "Test"}],
        [{"codigo": "TEST", "nombre": ""}],
        [{"codigo": 123, "nombre": "Test"}],
    ],
)
def test_rejects_invalid_pathology_catalog(
    service,
    apigen,
    invalid_response,
):
    apigen.listar_patologias.return_value = (
        invalid_response
    )

    with pytest.raises(BusinessRuleError) as exception:
        service.list_reanalysis_pathologies()

    assert_business_error(
        exception,
        "apigen_unavailable",
        502,
    )


def test_handles_pathology_catalog_failure(
    service,
    apigen,
):
    apigen.listar_patologias.side_effect = (
        RuntimeError("Integration unavailable")
    )

    with pytest.raises(BusinessRuleError) as exception:
        service.list_reanalysis_pathologies()

    assert_business_error(
        exception,
        "apigen_unavailable",
        502,
    )


# ============================================================
# REANALYSIS PREVIEW
# ============================================================


def test_preview_excludes_previously_analyzed_genes(
    service,
    repository,
):
    result = service.preview_reanalysis(
        STUDY_ID,
        PHYSICIAN_ID,
        "TEST",
    )

    assert result.study_id == STUDY_ID
    assert result.pathology_code == "TEST"

    assert result.candidate_genes == [
        "BRCA1",
        "BRCA2",
        "GLA",
    ]

    assert result.analyzed_genes == [
        "GAA",
        "GLA",
    ]

    assert result.excluded_genes == ["GLA"]

    assert result.pending_genes == [
        "BRCA1",
        "BRCA2",
    ]

    assert result.can_request is True
    assert result.has_pending_request is False

    repository.request_reanalysis.assert_not_called()


def test_preview_normalizes_candidate_genes(
    service,
    apigen,
):
    apigen.genes_por_patologia.return_value = [
        " brca1 ",
        "BRCA1",
        " gla ",
        "brca2",
    ]

    result = service.preview_reanalysis(
        STUDY_ID,
        PHYSICIAN_ID,
        " test ",
    )

    assert result.pathology_code == "TEST"

    assert result.candidate_genes == [
        "BRCA1",
        "BRCA2",
        "GLA",
    ]

    assert result.excluded_genes == ["GLA"]

    assert result.pending_genes == [
        "BRCA1",
        "BRCA2",
    ]


def test_preview_without_new_genes(
    service,
    apigen,
):
    apigen.genes_por_patologia.return_value = [
        "GLA",
        "GAA",
    ]

    result = service.preview_reanalysis(
        STUDY_ID,
        PHYSICIAN_ID,
        "TEST",
    )

    assert result.pending_genes == []
    assert result.excluded_genes == ["GAA", "GLA"]
    assert result.can_request is False


def test_preview_with_pending_request(
    service,
    repository,
    stored_request,
):
    repository.get_pending_reanalysis.return_value = (
        stored_request
    )

    result = service.preview_reanalysis(
        STUDY_ID,
        PHYSICIAN_ID,
        "TEST",
    )

    assert result.has_pending_request is True
    assert result.can_request is False


def test_preview_rejects_unknown_study(
    service,
    repository,
):
    repository.get_study.return_value = None

    with pytest.raises(BusinessRuleError) as exception:
        service.preview_reanalysis(
            STUDY_ID,
            PHYSICIAN_ID,
            "TEST",
        )

    assert_business_error(
        exception,
        "study_not_found",
        404,
    )


def test_preview_rejects_another_physicians_study(
    service,
    apigen,
):
    with pytest.raises(BusinessRuleError) as exception:
        service.preview_reanalysis(
            STUDY_ID,
            OTHER_PHYSICIAN_ID,
            "TEST",
        )

    assert_business_error(
        exception,
        "study_not_found",
        404,
    )

    apigen.listar_patologias.assert_not_called()


@pytest.mark.parametrize(
    "study_state",
    [
        "Creado",
        "Pagado",
        "Autorizado",
        "TurnoSacado",
        "ListoParaRetirar",
        "EnCaminoAlLaboratorioCentral",
        "EnLaboratorioCentral",
        "EnViajeACorea",
        "EnElAreaDeBioinformatica",
        "EnAnalisisPorUnBioinformatico",
    ],
)
def test_preview_requires_available_result_state(
    service,
    repository,
    study_state,
):
    repository.get_study.return_value["state"] = (
        study_state
    )

    with pytest.raises(BusinessRuleError) as exception:
        service.preview_reanalysis(
            STUDY_ID,
            PHYSICIAN_ID,
            "TEST",
        )

    assert_business_error(
        exception,
        "reanalysis_not_available",
        409,
    )


def test_preview_requires_existing_result(
    service,
    repository,
):
    repository.get_latest_result.return_value = None

    with pytest.raises(BusinessRuleError) as exception:
        service.preview_reanalysis(
            STUDY_ID,
            PHYSICIAN_ID,
            "TEST",
        )

    assert_business_error(
        exception,
        "result_not_available",
        404,
    )


@pytest.mark.parametrize(
    "invalid_result",
    [
        {"finished_at": None},
        {"result_pdf_path": None},
        {"outcome": "ADNInsuficiente"},
    ],
)
def test_preview_rejects_invalid_original_result(
    service,
    repository,
    invalid_result,
):
    repository.get_latest_result.return_value.update(
        invalid_result
    )

    with pytest.raises(BusinessRuleError) as exception:
        service.preview_reanalysis(
            STUDY_ID,
            PHYSICIAN_ID,
            "TEST",
        )

    assert_business_error(
        exception,
        "result_not_available",
        404,
    )


def test_preview_requires_raw_data(
    service,
    repository,
):
    repository.get_latest_raw_data.return_value = None

    with pytest.raises(BusinessRuleError) as exception:
        service.preview_reanalysis(
            STUDY_ID,
            PHYSICIAN_ID,
            "TEST",
        )

    assert_business_error(
        exception,
        "raw_data_required",
        409,
    )


def test_preview_rejects_outdated_raw_data(
    service,
    repository,
):
    repository.get_latest_resampling.return_value = {
        "created_at": "2026-12-02T12:00:00+00:00",
        "resolved_at": "2026-12-03T12:00:00+00:00",
    }

    with pytest.raises(BusinessRuleError) as exception:
        service.preview_reanalysis(
            STUDY_ID,
            PHYSICIAN_ID,
            "TEST",
        )

    assert_business_error(
        exception,
        "raw_data_required",
        409,
    )


def test_preview_rejects_unresolved_resampling(
    service,
    repository,
):
    repository.get_latest_resampling.return_value = {
        "created_at": "2026-11-30T12:00:00+00:00",
        "resolved_at": None,
    }

    with pytest.raises(BusinessRuleError) as exception:
        service.preview_reanalysis(
            STUDY_ID,
            PHYSICIAN_ID,
            "TEST",
        )

    assert_business_error(
        exception,
        "raw_data_required",
        409,
    )


def test_preview_rejects_open_analysis(
    service,
    repository,
):
    repository.get_open_analysis.return_value = {
        "id": 201,
        "finished_at": None,
    }

    with pytest.raises(BusinessRuleError) as exception:
        service.preview_reanalysis(
            STUDY_ID,
            PHYSICIAN_ID,
            "TEST",
        )

    assert_business_error(
        exception,
        "reanalysis_not_available",
        409,
    )


def test_preview_rejects_unknown_pathology(service):
    with pytest.raises(BusinessRuleError) as exception:
        service.preview_reanalysis(
            STUDY_ID,
            PHYSICIAN_ID,
            "UNKNOWN",
        )

    assert_business_error(
        exception,
        "reanalysis_pathology_not_found",
        404,
    )


def test_preview_rejects_associated_pathology(
    service,
    apigen,
):
    with pytest.raises(BusinessRuleError) as exception:
        service.preview_reanalysis(
            STUDY_ID,
            PHYSICIAN_ID,
            "FABRY",
        )

    assert_business_error(
        exception,
        "reanalysis_pathology_already_associated",
        409,
    )

    apigen.genes_por_patologia.assert_not_called()


def test_preview_requires_analyzed_gene_history(
    service,
    repository,
):
    repository.get_analyzed_genes.return_value = []

    with pytest.raises(BusinessRuleError) as exception:
        service.preview_reanalysis(
            STUDY_ID,
            PHYSICIAN_ID,
            "TEST",
        )

    assert_business_error(
        exception,
        "analyzed_gene_history_not_found",
        409,
    )


@pytest.mark.parametrize(
    "invalid_genes",
    [
        None,
        {},
        "BRCA1",
        [None],
        [123],
        [""],
        [" "],
    ],
)
def test_preview_rejects_invalid_gene_catalog(
    service,
    apigen,
    invalid_genes,
):
    apigen.genes_por_patologia.return_value = (
        invalid_genes
    )

    with pytest.raises(BusinessRuleError) as exception:
        service.preview_reanalysis(
            STUDY_ID,
            PHYSICIAN_ID,
            "TEST",
        )

    assert_business_error(
        exception,
        "apigen_unavailable",
        502,
    )


def test_preview_handles_gene_integration_failure(
    service,
    apigen,
):
    apigen.genes_por_patologia.side_effect = (
        RuntimeError("Integration unavailable")
    )

    with pytest.raises(BusinessRuleError) as exception:
        service.preview_reanalysis(
            STUDY_ID,
            PHYSICIAN_ID,
            "TEST",
        )

    assert_business_error(
        exception,
        "apigen_unavailable",
        502,
    )


# ============================================================
# REANALYSIS REQUEST
# ============================================================


def test_creates_pending_reanalysis_request(
    service,
    repository,
    stored_request,
):
    repository.request_reanalysis.return_value = (
        stored_request
    )

    original_study = deepcopy(
        repository.get_study.return_value
    )

    original_analysis = deepcopy(
        repository.get_latest_result.return_value
    )

    result = service.request_reanalysis(
        STUDY_ID,
        PHYSICIAN_ID,
        ReanalysisRequest(pathology_code="TEST"),
    )

    assert result.id == 400
    assert result.study_id == STUDY_ID
    assert result.original_analysis_id == ANALYSIS_ID
    assert result.status == "PendingDefinition"

    assert result.pending_genes == [
        "BRCA1",
        "BRCA2",
    ]

    assert result.excluded_genes == ["GLA"]
    assert result.uses_existing_raw_data is True
    assert result.payment_required is None

    repository.request_reanalysis.assert_called_once_with(
        study_id=STUDY_ID,
        user_id=PHYSICIAN_ID,
        pathology_code="TEST",
        pathology_name="Patología de prueba",
        candidate_genes=[
            "BRCA1",
            "BRCA2",
            "GLA",
        ],
    )

    assert (
        repository.get_study.return_value
        == original_study
    )

    assert (
        repository.get_latest_result.return_value
        == original_analysis
    )


def test_rejects_duplicate_reanalysis_request(
    service,
    repository,
    stored_request,
):
    repository.get_pending_reanalysis.return_value = (
        stored_request
    )

    with pytest.raises(BusinessRuleError) as exception:
        service.request_reanalysis(
            STUDY_ID,
            PHYSICIAN_ID,
            ReanalysisRequest(pathology_code="TEST"),
        )

    assert_business_error(
        exception,
        "reanalysis_already_requested",
        409,
    )

    repository.request_reanalysis.assert_not_called()


@pytest.mark.parametrize(
    "candidate_genes",
    [
        [],
        ["GLA"],
        ["GLA", "GAA"],
    ],
)
def test_rejects_request_without_new_genes(
    service,
    repository,
    apigen,
    candidate_genes,
):
    apigen.genes_por_patologia.return_value = (
        candidate_genes
    )

    with pytest.raises(BusinessRuleError) as exception:
        service.request_reanalysis(
            STUDY_ID,
            PHYSICIAN_ID,
            ReanalysisRequest(pathology_code="TEST"),
        )

    assert_business_error(
        exception,
        "reanalysis_no_new_genes",
        409,
    )

    repository.request_reanalysis.assert_not_called()


def test_request_revalidates_gene_catalog(
    service,
    repository,
    apigen,
):
    preview = service.preview_reanalysis(
        STUDY_ID,
        PHYSICIAN_ID,
        "TEST",
    )

    assert preview.can_request is True

    apigen.genes_por_patologia.return_value = [
        "GLA",
        "GAA",
    ]

    with pytest.raises(BusinessRuleError) as exception:
        service.request_reanalysis(
            STUDY_ID,
            PHYSICIAN_ID,
            ReanalysisRequest(pathology_code="TEST"),
        )

    assert_business_error(
        exception,
        "reanalysis_no_new_genes",
        409,
    )

    repository.request_reanalysis.assert_not_called()


@pytest.mark.parametrize(
    "database_message,expected_code,expected_status",
    [
        (
            "Study not found",
            "study_not_found",
            404,
        ),
        (
            "Study result is not available",
            "reanalysis_not_available",
            409,
        ),
        (
            "Completed analysis not found",
            "reanalysis_not_available",
            409,
        ),
        (
            "Study has an open analysis",
            "reanalysis_not_available",
            409,
        ),
        (
            "Current raw data not found",
            "raw_data_required",
            409,
        ),
        (
            "Pathology already associated with study",
            "reanalysis_pathology_already_associated",
            409,
        ),
        (
            "Study already has a pending reanalysis",
            "reanalysis_already_requested",
            409,
        ),
        (
            "Analyzed gene history not found",
            "analyzed_gene_history_not_found",
            409,
        ),
        (
            "No new genes to analyze",
            "reanalysis_no_new_genes",
            409,
        ),
        (
            "Pathology does not have associated genes",
            "reanalysis_no_new_genes",
            409,
        ),
    ],
)
def test_maps_database_business_errors(
    service,
    repository,
    database_message,
    expected_code,
    expected_status,
):
    repository.request_reanalysis.side_effect = (
        RuntimeError(database_message)
    )

    with pytest.raises(BusinessRuleError) as exception:
        service.request_reanalysis(
            STUDY_ID,
            PHYSICIAN_ID,
            ReanalysisRequest(pathology_code="TEST"),
        )

    assert_business_error(
        exception,
        expected_code,
        expected_status,
    )


def test_handles_uncertain_request_response(
    service,
    repository,
):
    repository.request_reanalysis.side_effect = (
        TimeoutError("Database response lost")
    )

    with pytest.raises(BusinessRuleError) as exception:
        service.request_reanalysis(
            STUDY_ID,
            PHYSICIAN_ID,
            ReanalysisRequest(pathology_code="TEST"),
        )

    assert_business_error(
        exception,
        "reanalysis_request_uncertain",
        503,
    )

    assert repository.request_reanalysis.call_count == 1


def test_recovers_existing_request_after_uncertain_response(
    service,
    repository,
    stored_request,
):
    def persist_then_fail(**kwargs):
        repository.get_pending_reanalysis.return_value = (
            stored_request
        )

        raise TimeoutError("Database response lost")

    repository.request_reanalysis.side_effect = (
        persist_then_fail
    )

    with pytest.raises(BusinessRuleError) as exception:
        service.request_reanalysis(
            STUDY_ID,
            PHYSICIAN_ID,
            ReanalysisRequest(pathology_code="TEST"),
        )

    assert_business_error(
        exception,
        "reanalysis_request_uncertain",
        503,
    )

    result = service.get_reanalysis_request(
        STUDY_ID,
        PHYSICIAN_ID,
    )

    assert result is not None
    assert result.id == stored_request["id"]
    assert result.status == "PendingDefinition"

    assert repository.request_reanalysis.call_count == 1


# ============================================================
# REANALYSIS CONSULTATION
# ============================================================


def test_returns_existing_reanalysis_request(
    service,
    repository,
    stored_request,
):
    repository.get_pending_reanalysis.return_value = (
        stored_request
    )

    result = service.get_reanalysis_request(
        STUDY_ID,
        PHYSICIAN_ID,
    )

    assert result is not None
    assert result.id == 400
    assert result.status == "PendingDefinition"


def test_returns_none_without_pending_request(service):
    result = service.get_reanalysis_request(
        STUDY_ID,
        PHYSICIAN_ID,
    )

    assert result is None


def test_cannot_consult_another_physicians_request(
    service,
    repository,
):
    with pytest.raises(BusinessRuleError) as exception:
        service.get_reanalysis_request(
            STUDY_ID,
            OTHER_PHYSICIAN_ID,
        )

    assert_business_error(
        exception,
        "study_not_found",
        404,
    )

    repository.get_pending_reanalysis.assert_not_called()


# ============================================================
# REPOSITORY RPC CONTRACT
# ============================================================


def test_repository_sends_expected_rpc_parameters(
    stored_request,
):
    database = Mock()

    database.rpc.return_value.execute.return_value.data = (
        stored_request
    )

    repository = BioinformaticsRepository(
        client=database
    )

    result = repository.request_reanalysis(
        study_id=STUDY_ID,
        user_id=PHYSICIAN_ID,
        pathology_code="TEST",
        pathology_name="Patología de prueba",
        candidate_genes=[
            "BRCA1",
            "BRCA2",
            "GLA",
        ],
    )

    database.rpc.assert_called_once_with(
        "request_study_reanalysis",
        {
            "p_study_id": STUDY_ID,
            "p_requested_by": PHYSICIAN_ID,
            "p_pathology_code": "TEST",
            "p_pathology_name": "Patología de prueba",
            "p_candidate_genes": [
                "BRCA1",
                "BRCA2",
                "GLA",
            ],
        },
    )

    assert result == stored_request


@pytest.mark.parametrize(
    "invalid_response",
    [
        None,
        [],
        "invalid",
        123,
    ],
)
def test_repository_rejects_invalid_rpc_response(
    invalid_response,
):
    database = Mock()

    database.rpc.return_value.execute.return_value.data = (
        invalid_response
    )

    repository = BioinformaticsRepository(
        client=database
    )

    with pytest.raises(RuntimeError):
        repository.request_reanalysis(
            study_id=STUDY_ID,
            user_id=PHYSICIAN_ID,
            pathology_code="TEST",
            pathology_name="Patología de prueba",
            candidate_genes=["BRCA1"],
        )


# ============================================================
# HTTP ENDPOINTS AND PERMISSIONS
# ============================================================


def test_physician_can_list_pathologies(
    client,
    login_as,
    api_service,
):
    login_as(
        Rol.MEDICO_TRATANTE,
        id=PHYSICIAN_ID,
    )

    response = client.get(
        f"{BASE_PATH}/reanalysis/pathologies"
    )

    assert response.status_code == 200
    assert len(response.json()) == 2


def test_physician_can_preview_reanalysis(
    client,
    login_as,
    api_service,
):
    login_as(
        Rol.MEDICO_TRATANTE,
        id=PHYSICIAN_ID,
    )

    response = client.post(
        f"{REANALYSIS_PATH}/preview",
        json={"pathology_code": "TEST"},
    )

    assert response.status_code == 200

    body = response.json()

    assert body["can_request"] is True
    assert body["excluded_genes"] == ["GLA"]

    assert body["pending_genes"] == [
        "BRCA1",
        "BRCA2",
    ]


def test_physician_can_request_reanalysis(
    client,
    login_as,
    api_service,
    repository,
    stored_request,
):
    login_as(
        Rol.MEDICO_TRATANTE,
        id=PHYSICIAN_ID,
    )

    repository.request_reanalysis.return_value = (
        stored_request
    )

    response = client.post(
        REANALYSIS_PATH,
        json={"pathology_code": "TEST"},
    )

    assert response.status_code == 201

    body = response.json()

    assert body["status"] == "PendingDefinition"
    assert body["uses_existing_raw_data"] is True
    assert body["payment_required"] is None


def test_physician_can_consult_pending_request(
    client,
    login_as,
    api_service,
    repository,
    stored_request,
):
    login_as(
        Rol.MEDICO_TRATANTE,
        id=PHYSICIAN_ID,
    )

    repository.get_pending_reanalysis.return_value = (
        stored_request
    )

    response = client.get(REANALYSIS_PATH)

    assert response.status_code == 200
    assert response.json()["id"] == 400


def test_consultation_without_pending_request(
    client,
    login_as,
    api_service,
):
    login_as(
        Rol.MEDICO_TRATANTE,
        id=PHYSICIAN_ID,
    )

    response = client.get(REANALYSIS_PATH)

    assert response.status_code == 200
    assert response.json() is None


@pytest.mark.parametrize(
    "role",
    [
        role
        for role in Rol
        if role != Rol.MEDICO_TRATANTE
    ],
)
@pytest.mark.parametrize(
    "method,path",
    [
        (
            "GET",
            f"{BASE_PATH}/reanalysis/pathologies",
        ),
        (
            "POST",
            f"{REANALYSIS_PATH}/preview",
        ),
        (
            "POST",
            REANALYSIS_PATH,
        ),
        (
            "GET",
            REANALYSIS_PATH,
        ),
    ],
)
def test_reanalysis_endpoints_reject_other_roles(
    client,
    login_as,
    api_service,
    repository,
    apigen,
    role,
    method,
    path,
):
    login_as(role)

    if method == "POST":
        response = client.post(
            path,
            json={"pathology_code": "TEST"},
        )
    else:
        response = client.get(path)

    assert response.status_code == 403

    repository.get_study.assert_not_called()
    repository.request_reanalysis.assert_not_called()
    apigen.listar_patologias.assert_not_called()


@pytest.mark.parametrize(
    "method,path",
    [
        (
            "POST",
            f"{REANALYSIS_PATH}/preview",
        ),
        (
            "POST",
            REANALYSIS_PATH,
        ),
        (
            "GET",
            REANALYSIS_PATH,
        ),
    ],
)
def test_physician_cannot_access_another_study(
    client,
    login_as,
    api_service,
    repository,
    method,
    path,
):
    login_as(
        Rol.MEDICO_TRATANTE,
        id=OTHER_PHYSICIAN_ID,
    )

    if method == "POST":
        response = client.post(
            path,
            json={"pathology_code": "TEST"},
        )
    else:
        response = client.get(path)

    assert response.status_code == 404

    repository.request_reanalysis.assert_not_called()


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"pathology_code": ""},
        {"pathology_code": None},
    ],
)
@pytest.mark.parametrize(
    "path",
    [
        f"{REANALYSIS_PATH}/preview",
        REANALYSIS_PATH,
    ],
)
def test_reanalysis_rejects_invalid_request_body(
    client,
    login_as,
    api_service,
    repository,
    payload,
    path,
):
    login_as(
        Rol.MEDICO_TRATANTE,
        id=PHYSICIAN_ID,
    )

    response = client.post(
        path,
        json=payload,
    )

    assert response.status_code == 422

    repository.request_reanalysis.assert_not_called()