from unittest.mock import Mock

import pytest

from app.modules.bioinformatica.repository import (
    RAW_DATA_BUCKET,
    BioinformaticsRepository,
)


@pytest.fixture
def database():
    return Mock()


@pytest.fixture
def repository(database):
    return BioinformaticsRepository(client=database)


@pytest.mark.parametrize(
    "filename,content_type",
    [
        ("report.pdf", "application/pdf"),
        ("variants.vcf", "application/octet-stream"),
        ("sequencing.fastq.gz", "application/gzip"),
        (
            "results.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ),
        ("archive.zip", "application/zip"),
        ("sample.fasta", "application/octet-stream"),
        ("alignment.bam", "application/octet-stream"),
        ("sample.unknownextension", "application/octet-stream"),
        ("raw_data", "application/octet-stream"),
        ("genetic report.pdf", "application/pdf"),
        ("análisis genético.pdf", "application/pdf"),
        ("遺伝子.fastq.gz", "application/gzip"),
        ("sample;report.pdf", "application/pdf"),
    ],
)
def test_preserves_original_file_metadata(
    repository,
    database,
    filename,
    content_type,
):
    content = b"\x00\x01\x02\xff\xfe\xfd"

    file_path = repository.upload_raw_data(
        study_id=155,
        content=content,
        filename=filename,
        content_type=content_type,
    )

    assert file_path.startswith("studies/155/")
    assert repository.get_raw_data_metadata(file_path) == (
        filename,
        content_type,
    )

    database.storage.from_.assert_called_once_with(RAW_DATA_BUCKET)

    database.storage.from_.return_value.upload.assert_called_once_with(
        path=file_path,
        file=content,
        file_options={
            "content-type": content_type,
            "upsert": "false",
        },
    )


@pytest.mark.parametrize(
    "filename,expected_filename",
    [
        ("../../report.pdf", "report.pdf"),
        (r"C:\Users\Test\report.pdf", "report.pdf"),
        ("folder/subfolder/report.pdf", "report.pdf"),
        ("report\r\n.pdf", "report.pdf"),
        ("report\x00.pdf", "report.pdf"),
        ("  report.pdf  ", "report.pdf"),
        ("", "study-155-raw-data.bin"),
        (None, "study-155-raw-data.bin"),
        (".", "study-155-raw-data.bin"),
        ("..", "study-155-raw-data.bin"),
    ],
)
def test_sanitizes_uploaded_filename(
    repository,
    filename,
    expected_filename,
):
    file_path = repository.upload_raw_data(
        study_id=155,
        content=b"raw data",
        filename=filename,
        content_type="application/octet-stream",
    )

    recovered_filename, _ = repository.get_raw_data_metadata(file_path)

    assert recovered_filename == expected_filename


@pytest.mark.parametrize(
    "filename,expected_content_types",
    [
        ("report.pdf", {"application/pdf"}),
        (
            "archive.zip",
            {
                "application/zip",
                "application/x-zip-compressed",
            },
        ),
        (
            "sample.unknownextension",
            {"application/octet-stream"},
        ),
        ("raw_data", {"application/octet-stream"}),
    ],
)
def test_guesses_missing_content_type(
    repository,
    filename,
    expected_content_types,
):
    file_path = repository.upload_raw_data(
        study_id=155,
        content=b"raw data",
        filename=filename,
        content_type=None,
    )

    recovered_filename, recovered_content_type = repository.get_raw_data_metadata(file_path)

    assert recovered_filename == filename
    assert recovered_content_type in expected_content_types


@pytest.mark.parametrize(
    "content_type",
    [
        "invalid",
        "application/",
        "/pdf",
        "application/pdf\r\nInjected: value",
        "application/pdf; invalid",
        "application/pdf\x00",
    ],
)
def test_replaces_invalid_content_type(
    repository,
    content_type,
):
    file_path = repository.upload_raw_data(
        study_id=155,
        content=b"raw data",
        filename="report.pdf",
        content_type=content_type,
    )

    assert repository.get_raw_data_metadata(file_path) == (
        "report.pdf",
        "application/octet-stream",
    )


@pytest.mark.parametrize(
    "file_path",
    [
        "studies/155/legacy-file",
        "studies/155/legacy-file.bin",
        "studies/155/identifier/unknown-metadata",
        "studies/155/identifier/v1-invalid",
        "studies/155/identifier/v1-",
        "studies/155/identifier/v1-%%%%",
        "studies/155/identifier/v1-W10",
        "studies/155/identifier/v1-e30",
    ],
)
def test_handles_legacy_or_invalid_metadata(
    repository,
    file_path,
):
    assert repository.get_raw_data_metadata(file_path) == (
        None,
        "application/octet-stream",
    )


def test_download_preserves_binary_content(repository, database):
    content = bytes(range(256))

    file_path = repository.upload_raw_data(
        study_id=155,
        content=content,
        filename="sample.fastq.gz",
        content_type="application/gzip",
    )

    bucket = database.storage.from_.return_value
    bucket.download.return_value = content

    downloaded_content = repository.download_raw_data(file_path)

    bucket.download.assert_called_once_with(file_path)

    assert downloaded_content == content


def test_uploads_with_same_filename_use_unique_paths(repository):
    first_path = repository.upload_raw_data(
        study_id=155,
        content=b"first file",
        filename="report.pdf",
        content_type="application/pdf",
    )

    second_path = repository.upload_raw_data(
        study_id=155,
        content=b"second file",
        filename="report.pdf",
        content_type="application/pdf",
    )

    assert first_path != second_path

    assert repository.get_raw_data_metadata(first_path) == (
        "report.pdf",
        "application/pdf",
    )

    assert repository.get_raw_data_metadata(second_path) == (
        "report.pdf",
        "application/pdf",
    )


def test_legacy_file_can_still_be_downloaded(repository, database):
    file_path = "studies/155/legacy-file"
    content = b"legacy raw data"

    bucket = database.storage.from_.return_value
    bucket.download.return_value = content

    assert repository.download_raw_data(file_path) == content

    bucket.download.assert_called_once_with(file_path)


def test_result_upload_preserves_pdf_format(repository, database):
    content = b"%PDF-1.7"

    file_path = repository.upload_result(
        study_id=155,
        analysis_id=20,
        content=content,
    )

    assert file_path.startswith("studies/155/analyses/20/")
    assert file_path.endswith(".pdf")

    database.storage.from_.assert_called_once_with("study-results")

    database.storage.from_.return_value.upload.assert_called_once_with(
        path=file_path,
        file=content,
        file_options={
            "content-type": "application/pdf",
            "upsert": "false",
        },
    )
