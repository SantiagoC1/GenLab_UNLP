from unittest.mock import Mock
from urllib.parse import quote

import pytest

from app.core.config import get_settings
from app.core.enums import Rol
from app.main import app
from app.modules.bioinformatica.repository import (
    ANALYSIS_STATE,
    IN_TRANSIT_STATE,
    RESULT_STATE,
    BioinformaticsRepository,
)
from app.modules.bioinformatica.service import (
    BioinformaticsService,
    get_service,
)

STUDY_ID = 155
ANALYSIS_ID = 20
RAW_DATA_ID = 300

BIOINFORMATICIAN_ID = "11111111-1111-4111-8111-111111111111"
OTHER_BIOINFORMATICIAN_ID = "22222222-2222-4222-8222-222222222222"
LAB_ADMIN_ID = "33333333-3333-4333-8333-333333333333"

TIMESTAMP = "2026-12-12T12:00:00+00:00"
LATER_TIMESTAMP = "2026-12-12T13:00:00+00:00"

FILE_PATH = f"studies/{STUDY_ID}/test-file"
FILE_CONTENT = bytes(range(256))

DOWNLOAD_PATH = f"/bioinformatica/analyses/{ANALYSIS_ID}/raw-data"
UPLOAD_PATH = f"/bioinformatica/studies/{STUDY_ID}/raw-data"


@pytest.fixture
def repository():
    repository = Mock(spec=BioinformaticsRepository)

    repository.get_analysis.return_value = {
        "id": ANALYSIS_ID,
        "study_id": STUDY_ID,
        "bioinformatician_id": BIOINFORMATICIAN_ID,
        "finished_at": None,
    }

    repository.get_study.return_value = {
        "id": STUDY_ID,
        "state": ANALYSIS_STATE,
    }

    repository.get_latest_raw_data.return_value = {
        "id": RAW_DATA_ID,
        "study_id": STUDY_ID,
        "file_path": FILE_PATH,
        "created_at": TIMESTAMP,
    }

    repository.get_latest_resampling.return_value = None

    repository.download_raw_data.return_value = FILE_CONTENT

    repository.get_raw_data_metadata.return_value = (
        "report.pdf",
        "application/pdf",
    )

    return repository


@pytest.fixture
def service(repository):
    return BioinformaticsService(
        repository=repository,
        apigen=Mock(),
    )


@pytest.fixture(autouse=True)
def api_service(service):
    previous_overrides = dict(app.dependency_overrides)

    app.dependency_overrides[get_service] = lambda: service

    yield service

    app.dependency_overrides.clear()
    app.dependency_overrides.update(previous_overrides)


@pytest.fixture
def authenticated_bioinformatician(login_as):
    return login_as(
        Rol.BIOINFORMATICO,
        id=BIOINFORMATICIAN_ID,
    )


@pytest.fixture
def authenticated_lab_admin(login_as):
    return login_as(
        Rol.ADMINISTRATIVO_LABORATORIO,
        id=LAB_ADMIN_ID,
    )


# ============================================================
# RAW DATA DOWNLOAD
# ============================================================


@pytest.mark.parametrize(
    "filename,content_type",
    [
        ("report.pdf", "application/pdf"),
        ("variants.vcf", "application/octet-stream"),
        ("sequences.fastq.gz", "application/gzip"),
        ("archive.zip", "application/zip"),
        ("alignment.bam", "application/octet-stream"),
        ("sample.unknownextension", "application/octet-stream"),
        ("raw_data", "application/octet-stream"),
        ("genetic report.pdf", "application/pdf"),
        ("análisis genético.pdf", "application/pdf"),
        ("遺伝子.fastq.gz", "application/gzip"),
        ("sample;report.pdf", "application/pdf"),
    ],
)
def test_download_preserves_filename_content_type_and_bytes(
    client,
    repository,
    authenticated_bioinformatician,
    filename,
    content_type,
):
    repository.get_raw_data_metadata.return_value = (
        filename,
        content_type,
    )

    response = client.get(DOWNLOAD_PATH)

    assert response.status_code == 200
    assert response.content == FILE_CONTENT
    assert response.headers["content-type"] == content_type

    encoded_filename = quote(filename, safe="")

    assert response.headers["content-disposition"] == (
        f"attachment; filename*=UTF-8''{encoded_filename}"
    )

    repository.get_analysis.assert_called_once_with(ANALYSIS_ID)
    repository.get_study.assert_called_once_with(STUDY_ID)
    repository.download_raw_data.assert_called_once_with(FILE_PATH)
    repository.get_raw_data_metadata.assert_called_once_with(FILE_PATH)


def test_download_legacy_file(
    client,
    repository,
    authenticated_bioinformatician,
):
    repository.get_raw_data_metadata.return_value = (
        None,
        "application/octet-stream",
    )

    response = client.get(DOWNLOAD_PATH)

    assert response.status_code == 200
    assert response.content == FILE_CONTENT

    assert response.headers["content-type"] == ("application/octet-stream")

    assert response.headers["content-disposition"] == (
        f"attachment; filename*=UTF-8''study-{STUDY_ID}-raw-data.bin"
    )


def test_download_includes_security_headers(
    client,
    authenticated_bioinformatician,
):
    response = client.get(DOWNLOAD_PATH)

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-content-type-options"] == "nosniff"


def test_download_exposes_content_disposition_through_cors(
    client,
    authenticated_bioinformatician,
):
    allowed_origins = get_settings().cors_origins_lista

    assert allowed_origins

    origin = allowed_origins[0]

    if origin == "*":
        origin = "http://localhost:5173"

    response = client.get(
        DOWNLOAD_PATH,
        headers={"Origin": origin},
    )

    assert response.status_code == 200

    assert response.headers["access-control-allow-origin"] in (
        origin,
        "*",
    )

    exposed_headers = {
        header.strip().lower()
        for header in response.headers["access-control-expose-headers"].split(",")
    }

    assert "content-disposition" in exposed_headers


# ============================================================
# DOWNLOAD AUTHORIZATION
# ============================================================


def test_rejects_unauthenticated_download(client, repository):
    response = client.get(DOWNLOAD_PATH)

    assert response.status_code == 401

    repository.get_analysis.assert_not_called()
    repository.download_raw_data.assert_not_called()


@pytest.mark.parametrize(
    "role",
    [
        Rol.PACIENTE,
        Rol.MEDICO_TRATANTE,
        Rol.ADMINISTRATIVO_LABORATORIO,
    ],
)
def test_rejects_download_from_unauthorized_role(
    client,
    repository,
    login_as,
    role,
):
    login_as(role)

    response = client.get(DOWNLOAD_PATH)

    assert response.status_code == 403

    repository.get_analysis.assert_not_called()
    repository.download_raw_data.assert_not_called()


def test_rejects_download_from_another_bioinformatician(
    client,
    repository,
    login_as,
):
    login_as(
        Rol.BIOINFORMATICO,
        id=OTHER_BIOINFORMATICIAN_ID,
    )

    response = client.get(DOWNLOAD_PATH)

    assert response.status_code == 403

    repository.download_raw_data.assert_not_called()
    repository.get_raw_data_metadata.assert_not_called()


# ============================================================
# DOWNLOAD BUSINESS RULES
# ============================================================


def test_rejects_download_for_missing_analysis(
    client,
    repository,
    authenticated_bioinformatician,
):
    repository.get_analysis.return_value = None

    response = client.get(DOWNLOAD_PATH)

    assert response.status_code == 404

    repository.download_raw_data.assert_not_called()


def test_rejects_download_for_missing_study(
    client,
    repository,
    authenticated_bioinformatician,
):
    repository.get_study.return_value = None

    response = client.get(DOWNLOAD_PATH)

    assert response.status_code == 404

    repository.download_raw_data.assert_not_called()


def test_rejects_download_for_finished_analysis(
    client,
    repository,
    authenticated_bioinformatician,
):
    repository.get_analysis.return_value["finished_at"] = TIMESTAMP

    response = client.get(DOWNLOAD_PATH)

    assert response.status_code == 409

    repository.download_raw_data.assert_not_called()


def test_rejects_download_for_unavailable_study(
    client,
    repository,
    authenticated_bioinformatician,
):
    repository.get_study.return_value["state"] = RESULT_STATE

    response = client.get(DOWNLOAD_PATH)

    assert response.status_code == 409

    repository.download_raw_data.assert_not_called()


def test_rejects_download_without_raw_data(
    client,
    repository,
    authenticated_bioinformatician,
):
    repository.get_latest_raw_data.return_value = None

    response = client.get(DOWNLOAD_PATH)

    assert response.status_code == 409

    repository.download_raw_data.assert_not_called()


def test_rejects_raw_data_older_than_resampling(
    client,
    repository,
    authenticated_bioinformatician,
):
    repository.get_latest_resampling.return_value = {
        "created_at": LATER_TIMESTAMP,
        "resolved_at": LATER_TIMESTAMP,
    }

    response = client.get(DOWNLOAD_PATH)

    assert response.status_code == 409

    repository.download_raw_data.assert_not_called()


def test_rejects_download_with_unresolved_resampling(
    client,
    repository,
    authenticated_bioinformatician,
):
    repository.get_latest_raw_data.return_value["created_at"] = LATER_TIMESTAMP

    repository.get_latest_resampling.return_value = {
        "created_at": TIMESTAMP,
        "resolved_at": None,
    }

    response = client.get(DOWNLOAD_PATH)

    assert response.status_code == 409

    repository.download_raw_data.assert_not_called()


def test_allows_download_after_resolved_resampling(
    client,
    repository,
    authenticated_bioinformatician,
):
    repository.get_latest_raw_data.return_value["created_at"] = LATER_TIMESTAMP

    repository.get_latest_resampling.return_value = {
        "created_at": TIMESTAMP,
        "resolved_at": TIMESTAMP,
    }

    response = client.get(DOWNLOAD_PATH)

    assert response.status_code == 200
    assert response.content == FILE_CONTENT

    repository.download_raw_data.assert_called_once_with(FILE_PATH)


def test_handles_storage_download_failure(
    client,
    repository,
    authenticated_bioinformatician,
):
    repository.download_raw_data.side_effect = RuntimeError("Storage unavailable")

    response = client.get(DOWNLOAD_PATH)

    assert response.status_code == 502


# ============================================================
# RAW DATA UPLOAD
# ============================================================


def test_upload_forwards_original_file_metadata(
    client,
    service,
    authenticated_lab_admin,
    monkeypatch,
):
    upload = Mock(
        return_value={
            "id": RAW_DATA_ID,
            "study_id": STUDY_ID,
            "file_path": FILE_PATH,
            "attached_by": LAB_ADMIN_ID,
            "created_at": TIMESTAMP,
        }
    )

    monkeypatch.setattr(service, "attach_raw_data", upload)

    response = client.post(
        UPLOAD_PATH,
        files={
            "file": (
                "sequences.fastq.gz",
                FILE_CONTENT,
                "application/gzip",
            )
        },
    )

    assert response.status_code == 201

    upload.assert_called_once_with(
        STUDY_ID,
        LAB_ADMIN_ID,
        FILE_CONTENT,
        filename="sequences.fastq.gz",
        content_type="application/gzip",
    )


def test_rejects_empty_upload(
    client,
    repository,
    authenticated_lab_admin,
):
    repository.get_study.return_value["state"] = IN_TRANSIT_STATE

    response = client.post(
        UPLOAD_PATH,
        files={
            "file": (
                "empty.pdf",
                b"",
                "application/pdf",
            )
        },
    )

    assert response.status_code == 422

    repository.upload_raw_data.assert_not_called()
    repository.attach_raw_data.assert_not_called()


def test_rejects_upload_for_unavailable_study(
    client,
    repository,
    authenticated_lab_admin,
):
    repository.get_study.return_value["state"] = RESULT_STATE

    response = client.post(
        UPLOAD_PATH,
        files={
            "file": (
                "report.pdf",
                FILE_CONTENT,
                "application/pdf",
            )
        },
    )

    assert response.status_code == 409

    repository.upload_raw_data.assert_not_called()
    repository.attach_raw_data.assert_not_called()


def test_rejects_unauthenticated_upload(client, repository):
    response = client.post(
        UPLOAD_PATH,
        files={
            "file": (
                "report.pdf",
                FILE_CONTENT,
                "application/pdf",
            )
        },
    )

    assert response.status_code == 401

    repository.upload_raw_data.assert_not_called()


@pytest.mark.parametrize(
    "role",
    [
        Rol.BIOINFORMATICO,
        Rol.PACIENTE,
        Rol.MEDICO_TRATANTE,
    ],
)
def test_rejects_upload_from_unauthorized_role(
    client,
    repository,
    login_as,
    role,
):
    login_as(role)

    response = client.post(
        UPLOAD_PATH,
        files={
            "file": (
                "report.pdf",
                FILE_CONTENT,
                "application/pdf",
            )
        },
    )

    assert response.status_code == 403

    repository.upload_raw_data.assert_not_called()


def test_handles_storage_upload_failure(
    client,
    repository,
    authenticated_lab_admin,
):
    repository.get_study.return_value["state"] = IN_TRANSIT_STATE

    repository.upload_raw_data.side_effect = RuntimeError("Storage unavailable")

    response = client.post(
        UPLOAD_PATH,
        files={
            "file": (
                "report.pdf",
                FILE_CONTENT,
                "application/pdf",
            )
        },
    )

    assert response.status_code == 502

    repository.attach_raw_data.assert_not_called()
