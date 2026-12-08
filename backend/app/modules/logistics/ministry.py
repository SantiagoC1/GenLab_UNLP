"""Simulated Ministry authorization for persisted logistics batches."""

import csv
import io
import time
from datetime import UTC, datetime

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas


EVALUATION_SECONDS = 5


def _sanitize_csv_value(value: object) -> str:
    """Prevent spreadsheet applications from interpreting text as formulas."""
    if value is None:
        return ""

    text = str(value)

    if (
        text.startswith(("\t", "\r", "\n"))
        or text.lstrip().startswith(("=", "+", "-", "@"))
    ):
        return "'" + text

    return text


def generate_patient_csv(patients: list[dict]) -> bytes:
    """Generate a CSV using persisted patient information."""
    output = io.StringIO(newline="")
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

    for patient in patients:
        writer.writerow(
            [
                patient["study_id"],
                _sanitize_csv_value(patient["dni"]),
                _sanitize_csv_value(patient["first_name"]),
                _sanitize_csv_value(patient["last_name"]),
                _sanitize_csv_value(patient["birth_date"]),
            ]
        )

    return output.getvalue().encode("utf-8-sig")


def generate_permit_pdf(
    batch_id: int,
    study_ids: list[int],
) -> bytes:
    """Generate a simulated Ministry authorization document."""
    output = io.BytesIO()

    document = canvas.Canvas(
        output,
        pagesize=A4,
    )

    width, height = A4

    document.setTitle(
        f"Permiso simulado - Lote {batch_id}"
    )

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

    issued_at = datetime.now(UTC).strftime(
        "%d/%m/%Y %H:%M UTC"
    )

    text.textLine(f"Número de lote: {batch_id}")
    text.textLine(f"Fecha de emisión: {issued_at}")
    text.textLine("Estado: AUTORIZADO")
    text.textLine(f"Cantidad de estudios: {len(study_ids)}")
    text.textLine("")
    text.textLine(
        "Se autoriza, dentro de la simulación del sistema GenLab,"
    )
    text.textLine(
        "el traslado de las muestras correspondientes al lote indicado."
    )
    text.textLine("")
    text.textLine("Estudios comprendidos en la autorización:")

    for study_id in study_ids:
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
    """Simulate Ministry evaluation and always return a permit."""
    reader = csv.DictReader(
        io.StringIO(
            csv_content.decode("utf-8-sig")
        )
    )

    study_ids = [
        int(row["study_id"])
        for row in reader
    ]

    time.sleep(EVALUATION_SECONDS)

    return generate_permit_pdf(
        batch_id=batch_id,
        study_ids=study_ids,
    )