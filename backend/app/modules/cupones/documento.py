"""The PDF of a coupon: what the patient or the doctor downloads and shows when paying.

Layout, from the top: the GenLab mark and name, the code as the hero element, the discount, the
state, the QR with its caption and a footer. Colors are the brand ones (docs/instrucciones_paleta
_genlab.md). Every piece of information is also told by its text and its shape, never by color
alone, so the page reads the same printed in black and white. The coupon has no validity date: the
state (Vigente, Usado...) is what says whether it can still be used.

The platform reads the code back from this PDF when a patient attaches it (the text "Código:"
followed by the code), so that line has to stay.
"""

import textwrap

from app.documentos import qr as qr_code
from app.documentos.pdf import Canvas, build_document, rgb, text_width
from app.modules.cupones.repositorio import Cupon

INK = rgb("#14122B")
MUTED = rgb("#565B73")
BRAND = rgb("#5B34D6")
SIGNAL = rgb("#B4531A")
PANEL = rgb("#EEF0F8")
HAIR = rgb("#D5D9E8")
OK = rgb("#09694A")
OK_SOFT = rgb("#E7F3EE")

LEFT, RIGHT = 56, 539
WIDTH = RIGHT - LEFT
# Label and colors of the state: (text color, fill).
STATE_COLORS = {"Vigente": (OK, OK_SOFT)}
INSTRUCTION = "Presentá este cupón al pagar tu estudio: adjuntá este PDF o ingresá el código."


def qr_de(codigo: str) -> list[list[bool]] | None:
    try:
        return qr_code.encode(codigo)
    except ValueError:
        return None


def documento_pdf(cupon: Cupon) -> bytes:
    page = Canvas()

    # Header: mark and name on the left, the kind of document on the right.
    page.mark(LEFT, 52, 54, BRAND, SIGNAL)
    page.text(LEFT + 66, 77, "GenLab", 22, bold=True, color=INK)
    title = "Cupón de descuento"
    page.text(RIGHT - text_width(title, 12), 77, title, 12, color=MUTED)
    page.line(LEFT, RIGHT, 106, HAIR)

    # The code: the hero. It shrinks only if a long code would not fit.
    page.rect(LEFT, 138, WIDTH, 168, fill=PANEL)
    page.text(LEFT + 28, 174, "Tu código", 12, color=MUTED)
    size = min(54.0, (WIDTH - 56) / (text_width(cupon.codigo, 1, bold=True) or 1))
    page.text(LEFT + 28, 240, cupon.codigo, size, bold=True, color=INK)
    page.text(LEFT + 28, 280, "Ingresalo al pagar tu estudio.", 12, color=MUTED)

    # The discount, second in the hierarchy.
    figure = f"{cupon.descuento}%"
    page.text(LEFT, 392, figure, 72, bold=True, color=BRAND)
    page.text(
        LEFT + text_width(figure, 72, bold=True) + 4, 392, "de descuento", 22, bold=True, color=INK
    )
    page.text(LEFT, 420, "sobre el importe de tu estudio", 12, color=MUTED)

    # The state, as a label with a border: readable in black and white too.
    page.text(LEFT, 470, "Estado", 12, color=MUTED)
    color, fill = STATE_COLORS.get(cupon.estado, (INK, PANEL))
    label_width = text_width(cupon.estado, 13, bold=True) + 32
    page.rect(LEFT, 482, label_width, 28, fill=fill, stroke=color, line_width=1)
    page.text(LEFT + 16, 501, cupon.estado, 13, bold=True, color=color)

    # The QR and what to do with it.
    modules = qr_de(cupon.codigo)
    text_x = LEFT
    if modules is not None:
        page.qr(modules, LEFT - 22, 548, 160)
        text_x = LEFT + 168
        page.text(text_x, 588, "Escaneá el código QR", 14, bold=True, color=INK)
        page.text(text_x, 608, "o ingresá el código al pagar.", 12, color=MUTED)
        text_x_top = 640
    else:
        text_x_top = 580
    for index, part in enumerate(textwrap.wrap(INSTRUCTION, 52 if modules else 80)):
        page.text(text_x, text_x_top + index * 16, part, 12, color=INK)

    # Footer.
    page.line(LEFT, RIGHT, 772, HAIR)
    # "Código: ..." is also what the platform reads when a patient attaches this PDF to apply the
    # coupon (presupuesto_pago.paciente.CODIGO_EN_EL_PDF): keep that label and the code together.
    page.text(LEFT, 792, f"Código: {cupon.codigo}", 10, bold=True, color=INK)
    footer = "GenLab · Laboratorio de genética"
    page.text(RIGHT - text_width(footer, 10), 792, footer, 10, color=MUTED)

    return build_document(page)
