"""The PDFs the patient prints to attend the appointment (M6-RF6)."""

from app.documentos.brand import (
    Card,
    Document,
    Field,
    format_date,
    format_time,
    title_case_name,
)
from app.modules.presupuesto_pago.repositorio import EstudioParaPresupuesto
from app.modules.turnos.reglas import ARG
from app.modules.turnos.repositorio import Laboratorio, Turno

# [assumption] The previous instructions and the legal text are placeholders: the laboratory has
# to provide the final wording.
INDICACIONES = (
    "Presentate 10 minutos antes del horario del turno.",
    "Llevá tu DNI y el consentimiento informado impreso, completo y firmado.",
    "Seguí las indicaciones previas a la extracción que te dio tu médico tratante (por ejemplo, "
    "si corresponde un ayuno).",
)
AVISO_CANCELACION = "Si no podés asistir, cancelá el turno desde la plataforma para liberarlo."
TIPO_DE_ESTUDIO = "Exoma clínico"


def orden_de_extraccion(
    turno: Turno, estudio: EstudioParaPresupuesto, laboratorio: Laboratorio
) -> bytes:
    inicio = turno.inicio.astimezone(ARG)
    paciente = [Field("Nombre", title_case_name(estudio.paciente), full=True)]
    if estudio.dni:
        paciente.append(Field("DNI", estudio.dni, full=True))
    documento = Document("Orden de extracción", reference=f"Estudio N° {estudio.id}")
    documento.title_block("Orden de extracción", f"Estudio de exoma clínico N° {estudio.id}")
    documento.cards(
        Card("Paciente", tuple(paciente)),
        Card(
            "Estudio",
            (
                Field("Número", str(estudio.id), full=True),
                Field("Tipo", TIPO_DE_ESTUDIO, full=True),
            ),
        ),
    )
    documento.cards(
        Card(
            "Turno",
            (
                Field("Fecha", format_date(inicio), size=18),
                Field("Hora", f"{format_time(inicio)} hs", size=18),
                Field("Laboratorio de extracción", laboratorio.nombre, size=13, full=True),
                Field("Dirección", laboratorio.direccion, size=13, full=True),
            ),
            highlight=True,
        )
    )
    documento.bullets("Indicaciones", INDICACIONES)
    documento.notice(AVISO_CANCELACION, label="Cancelación", tone="warn")
    return documento.build()


def consentimiento_informado(estudio: EstudioParaPresupuesto) -> bytes:
    documento = Document("Consentimiento informado", reference=f"Estudio N° {estudio.id}")
    documento.title_block("Consentimiento informado", "Estudio de exoma clínico")
    documento.cards(
        Card(
            "Paciente",
            (
                Field("Nombre", title_case_name(estudio.paciente)),
                Field("Estudio", f"N° {estudio.id}"),
            ),
        )
    )
    documento.paragraph(
        "Declaro que fui informado/a sobre el estudio de exoma clínico, sus alcances y sus "
        "limitaciones, y que autorizo la extracción de la muestra de sangre y el análisis "
        "genético para el estudio indicado por mi médico tratante.",
        size=12,
    )
    documento.paragraph(
        "Si el paciente es menor de edad, el consentimiento lo firman su madre, su padre o "
        "su tutor.",
        size=11,
    )
    documento.signature_lines(("Firma:", "Aclaración:", "DNI:", "Fecha:"))
    documento.space(14)
    documento.notice(
        "Imprimí este documento, completalo y firmalo. Se entrega en papel en el laboratorio "
        "de extracción el día del turno: no se sube a la plataforma.",
        label="Importante",
        tone="info",
    )
    return documento.build()
