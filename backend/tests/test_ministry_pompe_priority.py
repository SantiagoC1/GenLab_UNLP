import csv
import io
from unittest.mock import Mock

import pytest

from app.modules.logistics import ministry, repository


def build_patient(study_id: int, pompe_urgent: bool = False) -> dict:
    return {
        "study_id": study_id,
        "dni": "12345678",
        "first_name": "Test",
        "last_name": "Patient",
        "birth_date": "1990-01-01",
        "pompe_urgent": pompe_urgent,
    }


def read_csv(content: bytes) -> list[dict]:
    return list(csv.DictReader(io.StringIO(content.decode("utf-8-sig"))))


# ============================================================
# CSV PRIORITY
# ============================================================


@pytest.mark.parametrize(
    "studies,expected_order",
    [
        (
            [(75, False), (76, False), (105, True), (164, False)],
            [105, 75, 76, 164],
        ),
        (
            [(164, False), (105, False), (76, False), (75, False)],
            [75, 76, 105, 164],
        ),
        (
            [(164, True), (76, False), (105, True), (75, False)],
            [105, 164, 75, 76],
        ),
        (
            [(164, True), (105, True), (75, True)],
            [75, 105, 164],
        ),
        (
            [(105, True)],
            [105],
        ),
        (
            [(75, False)],
            [75],
        ),
        (
            [],
            [],
        ),
        (
            [(100, False), (2, False), (10, False)],
            [2, 10, 100],
        ),
    ],
)
def test_csv_prioritizes_urgent_pompe_studies(
    studies,
    expected_order,
):
    patients = [build_patient(study_id, urgent) for study_id, urgent in studies]

    rows = read_csv(ministry.generate_patient_csv(patients))

    assert [int(row["study_id"]) for row in rows] == expected_order

    expected_urgency = dict(studies)

    for row in rows:
        study_id = int(row["study_id"])

        assert row["pompe_urgent"] == ("Sí" if expected_urgency[study_id] else "No")


def test_csv_preserves_patient_information():
    patient = build_patient(105, True)

    rows = read_csv(ministry.generate_patient_csv([patient]))

    assert rows == [
        {
            "study_id": "105",
            "dni": "12345678",
            "first_name": "Test",
            "last_name": "Patient",
            "birth_date": "1990-01-01",
            "pompe_urgent": "Sí",
        }
    ]


def test_csv_does_not_modify_original_patient_order():
    patients = [
        build_patient(75),
        build_patient(105, True),
        build_patient(76),
    ]

    original_order = [patient["study_id"] for patient in patients]

    ministry.generate_patient_csv(patients)

    assert [patient["study_id"] for patient in patients] == original_order


def test_csv_supports_missing_urgency_information():
    patient = build_patient(75)
    del patient["pompe_urgent"]

    rows = read_csv(ministry.generate_patient_csv([patient]))

    assert rows[0]["pompe_urgent"] == "No"


@pytest.mark.parametrize(
    "value",
    [
        "=1+1",
        "+123",
        "-123",
        "@SUM(A1)",
        "\tTest",
        "\rTest",
        "\nTest",
        "  =1+1",
    ],
)
def test_csv_preserves_formula_injection_protection(value):
    patient = build_patient(105, True)
    patient["first_name"] = value

    rows = read_csv(ministry.generate_patient_csv([patient]))

    assert rows[0]["first_name"] == "'" + value
    assert rows[0]["pompe_urgent"] == "Sí"


# ============================================================
# PDF PRIORITY
# ============================================================


@pytest.mark.parametrize(
    "study_ids,urgent_study_ids,expected_lines",
    [
        (
            [75, 76, 105, 164],
            {105},
            [
                "  - Estudio #105 - POMPE URGENTE",
                "  - Estudio #75",
                "  - Estudio #76",
                "  - Estudio #164",
            ],
        ),
        (
            [164, 105, 76, 75],
            set(),
            [
                "  - Estudio #75",
                "  - Estudio #76",
                "  - Estudio #105",
                "  - Estudio #164",
            ],
        ),
        (
            [164, 76, 105, 75],
            {105, 164},
            [
                "  - Estudio #105 - POMPE URGENTE",
                "  - Estudio #164 - POMPE URGENTE",
                "  - Estudio #75",
                "  - Estudio #76",
            ],
        ),
        (
            [164, 105, 75],
            {75, 105, 164},
            [
                "  - Estudio #75 - POMPE URGENTE",
                "  - Estudio #105 - POMPE URGENTE",
                "  - Estudio #164 - POMPE URGENTE",
            ],
        ),
        (
            [105],
            {105},
            [
                "  - Estudio #105 - POMPE URGENTE",
            ],
        ),
        (
            [75],
            set(),
            [
                "  - Estudio #75",
            ],
        ),
    ],
)
def test_pdf_prioritizes_urgent_pompe_studies(
    monkeypatch,
    study_ids,
    urgent_study_ids,
    expected_lines,
):
    document = Mock()
    text = document.beginText.return_value

    monkeypatch.setattr(
        ministry.canvas,
        "Canvas",
        Mock(return_value=document),
    )

    ministry.generate_permit_pdf(
        batch_id=15,
        study_ids=study_ids,
        urgent_study_ids=urgent_study_ids,
    )

    study_lines = [
        call.args[0]
        for call in text.textLine.call_args_list
        if call.args[0].startswith("  - Estudio #")
    ]

    assert study_lines == expected_lines


def test_pdf_highlights_only_urgent_studies_in_bold(monkeypatch):
    document = Mock()
    text = document.beginText.return_value

    monkeypatch.setattr(
        ministry.canvas,
        "Canvas",
        Mock(return_value=document),
    )

    ministry.generate_permit_pdf(
        batch_id=15,
        study_ids=[75, 105, 76],
        urgent_study_ids={105},
    )

    current_font = None
    study_fonts = {}

    for call in text.method_calls:
        method_name = call[0]
        arguments = call.args

        if method_name == "setFont":
            current_font = arguments[0]

        if method_name == "textLine" and arguments[0].startswith("  - Estudio #"):
            study_fonts[arguments[0]] = current_font

    assert study_fonts == {
        "  - Estudio #105 - POMPE URGENTE": "Helvetica-Bold",
        "  - Estudio #75": "Helvetica",
        "  - Estudio #76": "Helvetica",
    }


def test_pdf_is_generated_with_urgent_studies():
    content = ministry.generate_permit_pdf(
        batch_id=15,
        study_ids=[75, 76, 105, 164],
        urgent_study_ids={105},
    )

    assert content.startswith(b"%PDF-")
    assert b"%%EOF" in content


def test_pdf_supports_previous_function_signature():
    content = ministry.generate_permit_pdf(
        batch_id=15,
        study_ids=[75, 76],
    )

    assert content.startswith(b"%PDF-")
    assert b"%%EOF" in content


# ============================================================
# MINISTRY AUTHORIZATION
# ============================================================


def test_authorization_preserves_urgency_from_csv(monkeypatch):
    patients = [
        build_patient(75),
        build_patient(76),
        build_patient(105, True),
        build_patient(164),
    ]

    csv_content = ministry.generate_patient_csv(patients)

    generate_pdf = Mock(return_value=b"%PDF-test")

    monkeypatch.setattr(
        ministry,
        "generate_permit_pdf",
        generate_pdf,
    )

    result = ministry.request_authorization(
        batch_id=15,
        csv_content=csv_content,
    )

    assert result == b"%PDF-test"

    generate_pdf.assert_called_once_with(
        batch_id=15,
        study_ids=[105, 75, 76, 164],
        urgent_study_ids={105},
    )


def test_authorization_preserves_multiple_urgent_studies(monkeypatch):
    patients = [
        build_patient(164, True),
        build_patient(76),
        build_patient(105, True),
        build_patient(75),
    ]

    generate_pdf = Mock(return_value=b"%PDF-test")

    monkeypatch.setattr(
        ministry,
        "generate_permit_pdf",
        generate_pdf,
    )

    ministry.request_authorization(
        batch_id=15,
        csv_content=ministry.generate_patient_csv(patients),
    )

    generate_pdf.assert_called_once_with(
        batch_id=15,
        study_ids=[105, 164, 75, 76],
        urgent_study_ids={105, 164},
    )


def test_authorization_supports_legacy_csv(monkeypatch):
    csv_content = (
        "study_id,dni,first_name,last_name,birth_date\n75,12345678,Test,Patient,1990-01-01\n"
    ).encode("utf-8-sig")

    generate_pdf = Mock(return_value=b"%PDF-test")

    monkeypatch.setattr(
        ministry,
        "generate_permit_pdf",
        generate_pdf,
    )

    ministry.request_authorization(
        batch_id=15,
        csv_content=csv_content,
    )

    generate_pdf.assert_called_once_with(
        batch_id=15,
        study_ids=[75],
        urgent_study_ids=set(),
    )


# ============================================================
# REPOSITORY
# ============================================================


def test_repository_retrieves_pompe_urgency(monkeypatch):
    database = Mock()

    studies_query = Mock()
    patients_query = Mock()

    studies_query.select.return_value = studies_query
    studies_query.eq.return_value = studies_query
    studies_query.order.return_value = studies_query

    studies_query.execute.return_value.data = [
        {
            "id": 75,
            "patient_id": "patient-1",
            "pompe_urgent": False,
        },
        {
            "id": 105,
            "patient_id": "patient-2",
            "pompe_urgent": True,
        },
    ]

    patients_query.select.return_value = patients_query
    patients_query.eq.return_value = patients_query
    patients_query.limit.return_value = patients_query

    patients_query.execute.return_value.data = [
        {
            "dni": "12345678",
            "first_name": "Test",
            "last_name": "Patient",
            "birth_date": "1990-01-01",
        }
    ]

    tables = {
        "studies": studies_query,
        "patients": patients_query,
    }

    database.table.side_effect = lambda name: tables[name]

    monkeypatch.setattr(
        repository,
        "supabase_admin",
        database,
    )

    patients = repository.get_batch_patients(15)

    studies_query.select.assert_called_once_with("id,patient_id,pompe_urgent")

    studies_query.eq.assert_called_once_with(
        "batch_id",
        15,
    )

    studies_query.order.assert_called_once_with("id")

    assert len(patients) == 2

    assert patients[0]["study_id"] == 75
    assert patients[0]["pompe_urgent"] is False

    assert patients[1]["study_id"] == 105
    assert patients[1]["pompe_urgent"] is True
