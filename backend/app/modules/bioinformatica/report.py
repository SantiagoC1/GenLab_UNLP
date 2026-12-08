from datetime import datetime
from html import escape
from io import BytesIO
from zoneinfo import ZoneInfo

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


PRIMARY_COLOR = colors.HexColor("#173B57")
SECONDARY_COLOR = colors.HexColor("#EAF1F6")
BORDER_COLOR = colors.HexColor("#D5DFE7")
TEXT_COLOR = colors.HexColor("#263238")

ARGENTINA_TIMEZONE = ZoneInfo(
    "America/Argentina/Buenos_Aires"
)


def _format_value(value) -> str:
    if value is None or value == "":
        return "-"

    return escape(str(value))


def _build_styles() -> dict:
    styles = getSampleStyleSheet()

    return {
        "title": ParagraphStyle(
            name="ReportTitle",
            parent=styles["Title"],
            fontName="Helvetica-Bold",
            fontSize=22,
            leading=26,
            textColor=PRIMARY_COLOR,
            alignment=TA_CENTER,
            spaceAfter=12,
        ),
        "subtitle": ParagraphStyle(
            name="ReportSubtitle",
            parent=styles["Normal"],
            fontSize=10,
            leading=14,
            alignment=TA_CENTER,
            textColor=TEXT_COLOR,
            spaceAfter=16,
        ),
        "section": ParagraphStyle(
            name="ReportSection",
            parent=styles["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=13,
            leading=17,
            textColor=PRIMARY_COLOR,
            spaceBefore=14,
            spaceAfter=8,
            keepWithNext=True,
        ),
        "body": ParagraphStyle(
            name="ReportBody",
            parent=styles["Normal"],
            fontSize=10,
            leading=14,
            textColor=TEXT_COLOR,
            spaceAfter=6,
        ),
        "cell": ParagraphStyle(
            name="ReportCell",
            parent=styles["Normal"],
            fontSize=9,
            leading=12,
            textColor=TEXT_COLOR,
            splitLongWords=True,
        ),
        "header": ParagraphStyle(
            name="ReportTableHeader",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=9,
            leading=12,
            textColor=colors.white,
        ),
    }


def _build_table(
    headers: list[str],
    rows: list[list],
    widths: list[float],
    styles: dict,
) -> Table:
    table_data = [
        [
            Paragraph(
                _format_value(header),
                styles["header"],
            )
            for header in headers
        ]
    ]

    for row in rows:
        table_data.append(
            [
                Paragraph(
                    _format_value(value),
                    styles["cell"],
                )
                for value in row
            ]
        )

    table = Table(
        table_data,
        colWidths=widths,
        repeatRows=1,
        hAlign="LEFT",
    )

    table.setStyle(
        TableStyle(
            [
                (
                    "BACKGROUND",
                    (0, 0),
                    (-1, 0),
                    PRIMARY_COLOR,
                ),
                (
                    "ROWBACKGROUNDS",
                    (0, 1),
                    (-1, -1),
                    [colors.white, SECONDARY_COLOR],
                ),
                (
                    "GRID",
                    (0, 0),
                    (-1, -1),
                    0.4,
                    BORDER_COLOR,
                ),
                (
                    "VALIGN",
                    (0, 0),
                    (-1, -1),
                    "TOP",
                ),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )

    return table


def _draw_footer(canvas, document) -> None:
    canvas.saveState()

    page_width, _ = A4

    canvas.setStrokeColor(BORDER_COLOR)

    canvas.line(
        18 * mm,
        17 * mm,
        page_width - 18 * mm,
        17 * mm,
    )

    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(TEXT_COLOR)

    canvas.drawString(
        18 * mm,
        12 * mm,
        "GenLab - Documento confidencial",
    )

    canvas.drawRightString(
        page_width - 18 * mm,
        12 * mm,
        f"Página {document.page}",
    )

    canvas.restoreState()


def generate_analysis_report(
    study: dict,
    analysis: dict,
    patient: dict,
    physician: dict,
    bioinformatician: dict,
    genes: list[dict],
    variants: list[dict],
    diagnoses: list[dict],
    secondary_findings: list[dict],
    outcome: str,
    generated_at: datetime,
) -> bytes:
    buffer = BytesIO()

    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=20 * mm,
        bottomMargin=24 * mm,
        title=f"GenLab - Estudio {study['id']}",
        author="GenLab",
    )

    styles = _build_styles()
    elements = []

    available_width = A4[0] - 36 * mm

    local_datetime = generated_at.astimezone(
        ARGENTINA_TIMEZONE
    )

    patient_name = (
        f"{patient.get('first_name', '')} "
        f"{patient.get('last_name', '')}"
    ).strip()

    physician_name = (
        f"{physician.get('first_name', '')} "
        f"{physician.get('last_name', '')}"
    ).strip()

    bioinformatician_name = (
        f"{bioinformatician.get('first_name', '')} "
        f"{bioinformatician.get('last_name', '')}"
    ).strip()

    elements.append(
        Paragraph("GenLab", styles["title"])
    )

    elements.append(
        Paragraph(
            "Informe de análisis genético",
            styles["subtitle"],
        )
    )

    elements.append(
        Paragraph(
            "1. Información del estudio",
            styles["section"],
        )
    )

    study_rows = [
        ["Estudio", study["id"]],
        ["Análisis", analysis["id"]],
        ["Paciente", patient_name],
        ["DNI", patient.get("dni")],
        ["Fecha de nacimiento", patient.get("birth_date")],
        ["Médico solicitante", physician_name],
        ["Bioinformático responsable", bioinformatician_name],
        [
            "Fecha de emisión",
            local_datetime.strftime("%d/%m/%Y %H:%M"),
        ],
    ]

    elements.append(
        _build_table(
            ["Campo", "Información"],
            study_rows,
            [
                available_width * 0.38,
                available_width * 0.62,
            ],
            styles,
        )
    )

    elements.append(
        Paragraph(
            "2. Resultado general",
            styles["section"],
        )
    )

    outcome_labels = {
        "Negativo": "Negativo",
        "ConVariantes": "Con variantes identificadas",
    }

    elements.append(
        Paragraph(
            f"<b>{_format_value(outcome_labels[outcome])}</b>",
            styles["body"],
        )
    )

    if not variants:
        elements.append(
            Paragraph(
                "No se registraron variantes en los genes analizados.",
                styles["body"],
            )
        )

    elements.append(
        Paragraph(
            "3. Genes analizados",
            styles["section"],
        )
    )

    gene_names = sorted(
        {item["gene"] for item in genes}
    )

    elements.append(
        Paragraph(
            _format_value(", ".join(gene_names)),
            styles["body"],
        )
    )

    elements.append(
        Paragraph(
            "4. Variantes identificadas",
            styles["section"],
        )
    )

    if variants:
        variant_rows = [
            [
                item["gene"],
                item["variant"],
                item["classification"],
                item["copies"],
            ]
            for item in variants
        ]

        elements.append(
            _build_table(
                [
                    "Gen",
                    "Variante",
                    "Clasificación",
                    "Copias",
                ],
                variant_rows,
                [
                    available_width * 0.14,
                    available_width * 0.43,
                    available_width * 0.30,
                    available_width * 0.13,
                ],
                styles,
            )
        )

    else:
        elements.append(
            Paragraph(
                "No se identificaron variantes.",
                styles["body"],
            )
        )

    elements.append(
        Paragraph(
            "5. Evaluación diagnóstica",
            styles["section"],
        )
    )

    if diagnoses:
        diagnosis_rows = [
            [
                item["pathology"],
                item["result"].capitalize(),
            ]
            for item in diagnoses
        ]

        elements.append(
            _build_table(
                ["Patología", "Resultado"],
                diagnosis_rows,
                [
                    available_width * 0.70,
                    available_width * 0.30,
                ],
                styles,
            )
        )

    else:
        elements.append(
            Paragraph(
                "No hay patologías asociadas para evaluar.",
                styles["body"],
            )
        )

    elements.append(
        Paragraph(
            "6. Hallazgos secundarios",
            styles["section"],
        )
    )

    if not study.get("secondary_findings", False):
        elements.append(
            Paragraph(
                "El estudio no incluye la búsqueda de "
                "hallazgos secundarios.",
                styles["body"],
            )
        )

    elif secondary_findings:
        finding_rows = [
            [
                item.get("gen"),
                item.get("variante"),
                item.get("condicion"),
                item.get("herencia"),
                item.get("copias"),
            ]
            for item in secondary_findings
        ]

        elements.append(
            _build_table(
                [
                    "Gen",
                    "Variante",
                    "Condición",
                    "Herencia",
                    "Copias",
                ],
                finding_rows,
                [
                    available_width * 0.13,
                    available_width * 0.30,
                    available_width * 0.28,
                    available_width * 0.18,
                    available_width * 0.11,
                ],
                styles,
            )
        )

    else:
        elements.append(
            Paragraph(
                "No se informaron hallazgos secundarios.",
                styles["body"],
            )
        )

    reevaluation_variants = [
        item
        for item in variants
        if item["classification"] in (
            "VUS",
            "Probablemente patogénica",
        )
    ]

    if reevaluation_variants:
        elements.append(
            Paragraph(
                "7. Variantes sujetas a reevaluación",
                styles["section"],
            )
        )

        elements.append(
            Paragraph(
                "Se registraron variantes cuya clasificación "
                "puede requerir una reevaluación posterior.",
                styles["body"],
            )
        )

        elements.append(
            _build_table(
                ["Variante", "Clasificación"],
                [
                    [
                        item["variant"],
                        item["classification"],
                    ]
                    for item in reevaluation_variants
                ],
                [
                    available_width * 0.55,
                    available_width * 0.45,
                ],
                styles,
            )
        )

    elements.append(Spacer(1, 12))

    elements.append(
        Paragraph(
            "La evaluación diagnóstica se basa en los datos "
            "registrados durante el análisis y en el catálogo "
            "consultado mediante APIGen. Su interpretación "
            "clínica corresponde al profesional médico.",
            styles["body"],
        )
    )

    document.build(
        elements,
        onFirstPage=_draw_footer,
        onLaterPages=_draw_footer,
    )

    result = buffer.getvalue()

    buffer.close()

    return result