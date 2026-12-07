"""Development-only Ministry of Health authorization simulator.

Documents and patient records are fictional.
Never use this module for real patient information.
"""

import csv
import io
from datetime import UTC, datetime

from app.documentos.brand import Card, Document, Field


def generate_patient_csv(study_ids: list[int]) -> bytes:
    """Create a fictional patient CSV for development testing."""
    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow(
        [
            "study_id",
            "dni",
            "first_name",
            "last_name",
            "birth_date",
        ]
    )

    for study_id in study_ids:
        writer.writerow(
            [
                study_id,
                str(30000000 + study_id),
                f"Paciente{study_id}",
                "Simulado",
                "2000-01-01",
            ]
        )

    return output.getvalue().encode("utf-8-sig")


def generate_test_pdf(batch_id: int) -> bytes:
    """The fictional permit of the batch as a GenLab document (`app.documentos.brand`)."""
    document = Document("Permiso del lote")
    document.title_block(f"SIMULACION - Permiso de prueba - Lote {batch_id}")
    document.cards(Card("Lote", (Field("Número", str(batch_id)),)))
    return document.build()


def request_authorization(
    batch_id: int,
    study_ids: list[int],
) -> dict:
    """Simulate a Ministry request with optional failure testing."""
    patient_csv = generate_patient_csv(study_ids)

    permit_pdf = generate_test_pdf(batch_id)

    return {
        "authorized": True,
        "csv_content": patient_csv,
        "permit_content": permit_pdf,
        "authorized_at": datetime.now(UTC),
        "error": None,
    }
