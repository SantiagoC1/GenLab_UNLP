import csv
import io
from datetime import UTC, datetime, timedelta
from unittest.mock import Mock

import pytest

from app.modules.logistics import ministry, repository, service


STARTED_AT = "2026-12-08T15:50:00.123456+00:00"

PATIENTS = [
    {
        "study_id": 101,
        "dni": "12345678",
        "first_name": "Test",
        "last_name": "Patient",
        "birth_date": "1990-01-01",
    }
]


@pytest.fixture
def authorization_repository(monkeypatch):
    batch = {
        "id": 15,
        "state": "Cerrado",
        "authorized_at": None,
        "authorization_started_at": None,
        "csv_path": None,
        "permit_pdf_path": None,
        "authorization_error": None,
    }

    documents = {}

    def get_batch(batch_id):
        assert batch_id == 15
        return batch.copy()

    def begin_authorization(batch_id):
        assert batch_id == 15

        if batch["authorization_started_at"] is not None:
            raise RuntimeError(
                "Batch authorization already started"
            )

        batch["authorization_started_at"] = STARTED_AT

        return batch.copy()

    def upload_document(path, content, content_type):
        assert path not in documents

        documents[path] = {
            "content": content,
            "content_type": content_type,
        }

    def authorize_batch(
        batch_id,
        started_at,
        csv_path,
        permit_pdf_path,
    ):
        assert batch_id == 15
        assert started_at == batch["authorization_started_at"]
        assert csv_path in documents
        assert permit_pdf_path in documents

        batch.update(
            {
                "state": "Autorizado",
                "authorized_at": STARTED_AT,
                "authorization_started_at": None,
                "csv_path": csv_path,
                "permit_pdf_path": permit_pdf_path,
                "authorization_error": None,
            }
        )

        return batch.copy()

    def record_error(batch_id, started_at, message):
        assert batch_id == 15
        assert started_at == batch["authorization_started_at"]
        assert batch["authorized_at"] is None

        batch["authorization_started_at"] = None
        batch["authorization_error"] = message

        return batch.copy()

    def remove_documents(paths):
        assert batch["authorization_started_at"] is None
        assert batch["authorized_at"] is None

        for path in paths:
            documents.pop(path, None)

    def download_document(path):
        return documents[path]["content"]

    operations = {
        "get_batch": Mock(side_effect=get_batch),
        "begin_batch_authorization": Mock(
            side_effect=begin_authorization
        ),
        "get_batch_patients": Mock(
            return_value=PATIENTS
        ),
        "upload_batch_document": Mock(
            side_effect=upload_document
        ),
        "authorize_batch": Mock(
            side_effect=authorize_batch
        ),
        "record_authorization_error": Mock(
            side_effect=record_error
        ),
        "remove_batch_documents": Mock(
            side_effect=remove_documents
        ),
        "download_batch_document": Mock(
            side_effect=download_document
        ),
    }

    for name, operation in operations.items():
        monkeypatch.setattr(
            repository,
            name,
            operation,
        )

    evaluation = Mock()

    monkeypatch.setattr(
        ministry.time,
        "sleep",
        evaluation,
    )

    return {
        "batch": batch,
        "documents": documents,
        "operations": operations,
        "evaluation": evaluation,
    }


def test_patient_csv_contains_expected_information():
    content = ministry.generate_patient_csv(PATIENTS)

    assert isinstance(content, bytes)

    rows = list(
        csv.DictReader(
            io.StringIO(
                content.decode("utf-8-sig")
            )
        )
    )

    assert len(rows) == 1

    assert rows[0] == {
        "study_id": "101",
        "dni": "12345678",
        "first_name": "Test",
        "last_name": "Patient",
        "birth_date": "1990-01-01",
    }


def test_ministry_generates_pdf_after_evaluation(monkeypatch):
    evaluation = Mock()

    monkeypatch.setattr(
        ministry.time,
        "sleep",
        evaluation,
    )

    csv_content = ministry.generate_patient_csv(
        PATIENTS
    )

    permit = ministry.request_authorization(
        batch_id=15,
        csv_content=csv_content,
    )

    evaluation.assert_called_once_with(5)

    assert permit.startswith(b"%PDF-")
    assert b"%%EOF" in permit


@pytest.mark.parametrize(
    ("elapsed_seconds", "expected"),
    [
        (0, True),
        (5, True),
        (119, True),
        (120, False),
        (121, False),
        (300, False),
    ],
)
def test_authorization_reservation_expiration(
    elapsed_seconds,
    expected,
):
    now = datetime.now(UTC)

    started_at = now - timedelta(
        seconds=elapsed_seconds
    )

    assert (
        service._is_authorization_pending(
            started_at,
            now,
        )
        is expected
    )


def test_missing_reservation_is_not_pending():
    assert not service._is_authorization_pending(
        None
    )


def test_authorization_attempts_have_isolated_paths():
    first = datetime.fromisoformat(
        STARTED_AT
    )

    second = first + timedelta(seconds=121)

    first_paths = (
        service._build_authorization_document_paths(
            15,
            first,
        )
    )

    second_paths = (
        service._build_authorization_document_paths(
            15,
            second,
        )
    )

    assert first_paths[0] != second_paths[0]
    assert first_paths[1] != second_paths[1]


def test_authorization_path_matches_postgresql_format():
    csv_path, permit_path = (
        service._build_authorization_document_paths(
            15,
            STARTED_AT,
        )
    )

    prefix = (
        "batches/15/attempts/"
        "20261208T155000123456Z"
    )

    assert csv_path == f"{prefix}/patients.csv"
    assert permit_path == f"{prefix}/permit.pdf"


@pytest.mark.parametrize(
    ("path", "filename", "expected"),
    [
        (
            "batches/15/patients.csv",
            "patients.csv",
            True,
        ),
        (
            "batches/15/permit.pdf",
            "permit.pdf",
            True,
        ),
        (
            "batches/15/attempts/"
            "20261208T155000123456Z/patients.csv",
            "patients.csv",
            True,
        ),
        (
            "batches/16/patients.csv",
            "patients.csv",
            False,
        ),
        (
            "batches/15/attempts/../patients.csv",
            "patients.csv",
            False,
        ),
        (
            "batches/15/permit.pdf",
            "patients.csv",
            False,
        ),
    ],
)
def test_document_path_validation(
    path,
    filename,
    expected,
):
    assert (
        service._is_valid_batch_document_path(
            15,
            path,
            filename,
        )
        is expected
    )


def test_closed_batch_is_authorized(
    authorization_repository,
):
    result = service.authorize_closed_batch(15)

    batch = authorization_repository["batch"]
    documents = authorization_repository["documents"]
    operations = authorization_repository["operations"]

    assert result["batch_id"] == 15
    assert result["state"] == "Autorizado"
    assert result["has_csv"] is True
    assert result["has_permit"] is True

    assert batch["state"] == "Autorizado"
    assert batch["authorization_started_at"] is None

    assert len(documents) == 2

    assert batch["csv_path"] in documents
    assert batch["permit_pdf_path"] in documents

    operations[
        "begin_batch_authorization"
    ].assert_called_once_with(15)

    operations[
        "authorize_batch"
    ].assert_called_once()

    authorization_repository[
        "evaluation"
    ].assert_called_once_with(5)


def test_authorization_is_idempotent(
    authorization_repository,
):
    first = service.authorize_closed_batch(15)
    second = service.authorize_closed_batch(15)

    operations = authorization_repository["operations"]

    assert first == second

    operations[
        "begin_batch_authorization"
    ].assert_called_once()

    operations[
        "authorize_batch"
    ].assert_called_once()

    assert operations[
        "upload_batch_document"
    ].call_count == 2


def test_open_batch_cannot_be_authorized(
    authorization_repository,
):
    authorization_repository["batch"]["state"] = (
        "Abierto"
    )

    with pytest.raises(
        service.BusinessRuleError
    ):
        service.authorize_closed_batch(15)

    authorization_repository["operations"][
        "begin_batch_authorization"
    ].assert_not_called()


def test_duplicate_authorization_is_rejected(
    authorization_repository,
):
    authorization_repository["batch"][
        "authorization_started_at"
    ] = STARTED_AT

    with pytest.raises(
        service.BusinessRuleError
    ):
        service.authorize_closed_batch(15)

    authorization_repository["operations"][
        "upload_batch_document"
    ].assert_not_called()


def test_empty_batch_cannot_be_authorized(
    authorization_repository,
):
    operations = authorization_repository["operations"]

    operations[
        "begin_batch_authorization"
    ].side_effect = RuntimeError(
        "Batch has no studies"
    )

    with pytest.raises(
        service.BusinessRuleError
    ):
        service.authorize_closed_batch(15)

    operations[
        "upload_batch_document"
    ].assert_not_called()


def test_invalid_permit_releases_reservation(
    authorization_repository,
    monkeypatch,
):
    monkeypatch.setattr(
        ministry,
        "request_authorization",
        Mock(return_value=b"Invalid PDF"),
    )

    with pytest.raises(
        service.BusinessRuleError
    ):
        service.authorize_closed_batch(15)

    batch = authorization_repository["batch"]
    operations = authorization_repository["operations"]

    assert batch["state"] == "Cerrado"
    assert batch["authorized_at"] is None
    assert batch["authorization_started_at"] is None
    assert batch["authorization_error"]

    assert not authorization_repository["documents"]

    operations[
        "record_authorization_error"
    ].assert_called_once()

    operations[
        "remove_batch_documents"
    ].assert_called_once()

    operations[
        "authorize_batch"
    ].assert_not_called()


def test_failed_finalization_releases_reservation(
    authorization_repository,
):
    operations = authorization_repository["operations"]

    operations[
        "authorize_batch"
    ].side_effect = RuntimeError(
        "Database connection failed"
    )

    with pytest.raises(
        service.BusinessRuleError
    ):
        service.authorize_closed_batch(15)

    batch = authorization_repository["batch"]

    assert batch["state"] == "Cerrado"
    assert batch["authorization_started_at"] is None
    assert batch["authorized_at"] is None

    assert not authorization_repository["documents"]

    operations[
        "record_authorization_error"
    ].assert_called_once()

    operations[
        "remove_batch_documents"
    ].assert_called_once()


def test_lost_confirmation_preserves_authorized_documents(
    authorization_repository,
):
    operations = authorization_repository["operations"]

    original_finalize = operations[
        "authorize_batch"
    ].side_effect

    def finalize_and_disconnect(**kwargs):
        original_finalize(**kwargs)

        raise ConnectionError(
            "Response lost after database commit"
        )

    operations[
        "authorize_batch"
    ].side_effect = finalize_and_disconnect

    result = service.authorize_closed_batch(15)

    assert result["state"] == "Autorizado"

    assert len(
        authorization_repository["documents"]
    ) == 2

    operations[
        "remove_batch_documents"
    ].assert_not_called()

    operations[
        "record_authorization_error"
    ].assert_not_called()


def test_uncertain_recovery_preserves_documents(
    authorization_repository,
):
    operations = authorization_repository["operations"]

    operations[
        "authorize_batch"
    ].side_effect = ConnectionError(
        "Unable to confirm finalization"
    )

    operations[
        "record_authorization_error"
    ].side_effect = ConnectionError(
        "Unable to confirm reservation release"
    )

    with pytest.raises(
        service.BusinessRuleError
    ):
        service.authorize_closed_batch(15)

    assert len(
        authorization_repository["documents"]
    ) == 2

    operations[
        "remove_batch_documents"
    ].assert_not_called()


def test_failed_cleanup_does_not_block_new_attempt(
    authorization_repository,
):
    operations = authorization_repository["operations"]

    operations[
        "authorize_batch"
    ].side_effect = RuntimeError(
        "Finalization failed"
    )

    operations[
        "remove_batch_documents"
    ].side_effect = RuntimeError(
        "Storage unavailable"
    )

    with pytest.raises(
        service.BusinessRuleError
    ):
        service.authorize_closed_batch(15)

    batch = authorization_repository["batch"]

    assert batch["state"] == "Cerrado"
    assert batch["authorization_started_at"] is None
    assert batch["authorization_error"]

    assert len(
        authorization_repository["documents"]
    ) == 2


@pytest.mark.parametrize(
    ("document_type", "expected_media_type", "expected_filename"),
    [
        (
            "csv",
            "text/csv",
            "GenLab-lote-15-pacientes.csv",
        ),
        (
            "permit",
            "application/pdf",
            "GenLab-lote-15-permiso.pdf",
        ),
    ],
)
def test_authorized_documents_can_be_downloaded(
    authorization_repository,
    document_type,
    expected_media_type,
    expected_filename,
):
    service.authorize_closed_batch(15)

    content, media_type, filename = (
        service.get_authorized_batch_document(
            15,
            document_type,
        )
    )

    assert content
    assert media_type == expected_media_type
    assert filename == expected_filename

    if document_type == "permit":
        assert content.startswith(b"%PDF-")


def test_unauthorized_documents_cannot_be_downloaded(
    authorization_repository,
):
    with pytest.raises(
        service.BusinessRuleError
    ):
        service.get_authorized_batch_document(
            15,
            "permit",
        )

    authorization_repository["operations"][
        "download_batch_document"
    ].assert_not_called()


def test_document_from_another_batch_is_rejected(
    authorization_repository,
):
    service.authorize_closed_batch(15)

    authorization_repository["batch"][
        "permit_pdf_path"
    ] = "batches/16/permit.pdf"

    with pytest.raises(
        service.BusinessRuleError
    ):
        service.get_authorized_batch_document(
            15,
            "permit",
        )

    authorization_repository["operations"][
        "download_batch_document"
    ].assert_not_called()


def test_invalid_document_type_is_rejected(
    authorization_repository,
):
    with pytest.raises(
        service.BusinessRuleError
    ):
        service.get_authorized_batch_document(
            15,
            "unknown",
        )

    authorization_repository["operations"][
        "download_batch_document"
    ].assert_not_called()


def test_corrupted_permit_cannot_be_downloaded(
    authorization_repository,
):
    service.authorize_closed_batch(15)

    authorization_repository["operations"][
        "download_batch_document"
    ].side_effect = None

    authorization_repository["operations"][
        "download_batch_document"
    ].return_value = b"Invalid PDF"

    with pytest.raises(
        service.BusinessRuleError
    ):
        service.get_authorized_batch_document(
            15,
            "permit",
        )