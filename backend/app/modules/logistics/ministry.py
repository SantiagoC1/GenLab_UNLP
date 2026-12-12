"""Simulated Ministry authorization for persisted logistics batches."""

import csv
import io
from datetime import UTC, datetime

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas


def _sanitize_csv_value(value: object) -> str:
    """Prevent spreadsheet applications from interpreting text as formulas."""
    if value is None:
        return ""

    text = str(value)

    if text.startswith(("\t", "\r", "\n")) or text.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + text

    return text


def _sort_studies(studies: list[dict]) -> list[dict]:
    """Prioritize urgent Pompe studies and preserve ascending study order."""
    return sorted(
        studies,
        key=lambda study: (
            not study.get("pompe_urgent", False),
            int(study["study_id"]),
        ),
    )


def generate_patient_csv(patients: list[dict]) -> bytes:
    """Generate a CSV with urgent Pompe studies listed first."""
    output = io.StringIO(newline="")
    writer = csv.writer(output)

    writer.writerow(
        [
            "study_id",
            "dni",
            "first_name",
            "last_name",
            "birth_date",
            "pompe_urgent",
        ]
    )

    for patient in _sort_studies(patients):
        writer.writerow(
            [
                patient["study_id"],
                _sanitize_csv_value(patient["dni"]),
                _sanitize_csv_value(patient["first_name"]),
                _sanitize_csv_value(patient["last_name"]),
                _sanitize_csv_value(patient["birth_date"]),
                "Sí" if patient.get("pompe_urgent", False) else "No",
            ]
        )

    return output.getvalue().encode("utf-8-sig")


def generate_permit_pdf(
    batch_id: int,
    study_ids: list[int],
    urgent_study_ids: set[int] | None = None,
) -> bytes:
    """Generate a simulated Ministry permit with urgent studies first."""
    urgent_study_ids = urgent_study_ids or set()

    studies = _sort_studies(
        [
            {
                "study_id": study_id,
                "pompe_urgent": study_id in urgent_study_ids,
            }
            for study_id in study_ids
        ]
    )

    output = io.BytesIO()

    document = canvas.Canvas(
        output,
        pagesize=A4,
    )

    width, height = A4

    document.setTitle(f"Permiso simulado - Lote {batch_id}")

    document.setFont("Helvetica-Bold", 19)
    document.drawCentredString(
        width / 2,
        height - 65,
        "Ministerio de Salud",
    )

    document.setFont("Helvetica-Bold", 15)
    document.drawCentredString(
        width / 2,
        height - 95,
        "Autorización de traslado de muestras",
    )

    document.setFont("Helvetica-Bold", 12)
    document.drawCentredString(
        width / 2,
        height - 125,
        "DOCUMENTO SIMULADO - SIN VALIDEZ OFICIAL",
    )

    document.line(
        50,
        height - 145,
        width - 50,
        height - 145,
    )

    text = document.beginText(
        50,
        height - 180,
    )

    text.setFont("Helvetica", 11)
    text.setLeading(22)

    issued_at = datetime.now(UTC).strftime("%d/%m/%Y %H:%M UTC")

    text.textLine(f"Número de lote: {batch_id}")
    text.textLine(f"Fecha de emisión: {issued_at}")
    text.textLine("Estado: AUTORIZADO")
    text.textLine(f"Cantidad de estudios: {len(studies)}")
    text.textLine("")
    text.textLine("Se autoriza, dentro de la simulación del sistema GenLab,")
    text.textLine("el traslado de las muestras correspondientes al lote indicado.")
    text.textLine("")
    text.textLine("Estudios comprendidos en la autorización:")

    for study in studies:
        study_id = study["study_id"]

        if study["pompe_urgent"]:
            text.setFont("Helvetica-Bold", 11)
            text.textLine(f"  - Estudio #{study_id} - POMPE URGENTE")
        else:
            text.setFont("Helvetica", 11)
            text.textLine(f"  - Estudio #{study_id}")

    document.drawText(text)

    document.setFont("Helvetica", 9)
    document.drawCentredString(
        width / 2,
        55,
        "GenLab - Integración simulada del Ministerio de Salud",
    )

    document.showPage()
    document.save()

    return output.getvalue()


def request_authorization(
    batch_id: int,
    csv_content: bytes,
) -> bytes:
    """Simulate the Ministry evaluation and always return a permit.

    It answers right away: the request that calls it must not hold a server thread waiting.
    The batch stays reserved ("evaluating") only while the documents are built and saved.
    """
    reader = csv.DictReader(io.StringIO(csv_content.decode("utf-8-sig")))

    study_ids = []
    urgent_study_ids = set()

    for row in reader:
        study_id = int(row["study_id"])
        study_ids.append(study_id)

        if row.get("pompe_urgent") == "Sí":
            urgent_study_ids.add(study_id)

    return generate_permit_pdf(
        batch_id=batch_id,
        study_ids=study_ids,
        urgent_study_ids=urgent_study_ids,
    )
