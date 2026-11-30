import re

import pytest

from app.documentos import qr
from app.documentos.pdf import Line, build_pdf


def test_los_bits_de_formato_del_qr_son_los_del_estandar():
    # Level L with mask 0 is 111011111000100 in ISO/IEC 18004.
    assert qr._format_bits() == 0b111011111000100


def test_el_qr_elige_la_version_segun_el_largo():
    assert len(qr.encode("CUP-0001")) == 21
    assert len(qr.encode("CUP-2026-ABCDEF-0000001")) == 25


def test_el_qr_rechaza_un_texto_demasiado_largo():
    with pytest.raises(ValueError):
        qr.encode("x" * (qr.MAX_BYTES + 1))


def test_el_qr_tiene_los_tres_cuadros_de_posicion():
    modules = qr.encode("CUP-0001")
    for x, y in ((0, 0), (14, 0), (0, 14)):
        assert all(modules[y][x + i] for i in range(7))
        assert all(modules[y + 6][x + i] for i in range(7))
        assert not modules[y + 1][x + 1]


def test_el_svg_del_qr_es_un_svg():
    svg = qr.to_svg(qr.encode("CUP-0001"))
    assert svg.startswith("<svg") and svg.endswith("</svg>")


def test_el_pdf_tiene_una_estructura_valida_y_el_texto():
    pdf = build_pdf(
        [Line("Orden (de) extracción", 20), Line("Texto \\ largo " * 20, 12)], qr.encode("A")
    )
    assert pdf.startswith(b"%PDF-1.4")
    assert pdf.rstrip().endswith(b"%%EOF")
    assert b"extracci\xf3n" in pdf  # WinAnsi accent
    startxref = int(re.search(rb"startxref\n(\d+)", pdf).group(1))
    assert pdf[startxref : startxref + 4] == b"xref"
    entries = re.findall(rb"(\d{10}) 00000 n", pdf)
    for number, offset in enumerate(entries, start=1):
        assert pdf[int(offset) :].startswith(b"%d 0 obj" % number)


# --- the designed documents (Canvas) and the coupon PDF ---------------------------------------


def _structure_is_valid(pdf: bytes) -> bool:
    startxref = int(re.search(rb"startxref\n(\d+)", pdf).group(1))
    entries = re.findall(rb"(\d{10}) 00000 n", pdf)
    return (
        pdf.startswith(b"%PDF-1.4")
        and pdf.rstrip().endswith(b"%%EOF")
        and pdf[startxref : startxref + 4] == b"xref"
        and all(pdf[int(o) :].startswith(b"%d 0 obj" % n) for n, o in enumerate(entries, start=1))
    )


def test_el_canvas_arma_un_pdf_valido_con_las_dos_fuentes():
    from app.documentos.pdf import Canvas, build_document, rgb

    page = Canvas()
    page.rect(56, 100, 200, 50, fill=rgb("#EEF0F8"), stroke=rgb("#14122B"))
    page.line(56, 300, 200, rgb("#D5D9E8"))
    page.text(60, 130, "Normal (con) acentos: extracción", 12)
    page.text(60, 160, "Negrita", 20, bold=True, color=rgb("#5B34D6"))
    page.mark(56, 20, 54, rgb("#5B34D6"), rgb("#B4531A"))
    page.qr(qr.encode("A"), 56, 300, 100)
    pdf = build_document(page)

    assert _structure_is_valid(pdf)
    assert b"/BaseFont /Helvetica " in pdf and b"/BaseFont /Helvetica-Bold " in pdf
    assert b"/F2 20.00 Tf" in pdf and b"extracci\xf3n" in pdf


def test_rgb_convierte_un_color_hexadecimal():
    from app.documentos.pdf import rgb

    assert rgb("#FF0000") == (1.0, 0.0, 0.0)
    assert rgb("#000000") == (0.0, 0.0, 0.0)


def test_el_ancho_estimado_del_texto_crece_con_el_largo_y_con_la_negrita():
    from app.documentos.pdf import text_width

    assert text_width("CUP-0001", 20) > text_width("CUP", 20)
    assert text_width("CUP-0001", 20, bold=True) > text_width("CUP-0001", 20)


def test_el_logo_son_trazos_validos_para_pdf():
    from app.documentos import logo
    from app.documentos.pdf import _path

    assert len(logo.SUBPATHS) > 1
    operators = _path("".join(logo.SUBPATHS[0])).split()
    assert operators[2] == b"m" and operators[-1] == b"h" and b"c" in operators


def test_el_pdf_del_cupon_tiene_el_codigo_el_descuento_y_el_estado():
    from datetime import UTC, datetime

    from app.modules.cupones.documento import documento_pdf
    from app.modules.cupones.repositorio import Cupon

    for estado in ("Vigente", "Usado"):
        pdf = documento_pdf(Cupon("CUP-0007", 35, estado, datetime.now(UTC)))

        assert _structure_is_valid(pdf)
        assert b"(CUP-0007) Tj" in pdf
        assert b"(35%) Tj" in pdf
        assert b"(%s) Tj" % estado.encode() in pdf
        assert b"GenLab" in pdf and b"/Helvetica-Bold" in pdf
        assert b"/F2 " in pdf  # the code and the discount are in bold


def test_el_codigo_largo_del_cupon_se_achica_para_entrar_en_la_pagina():
    from datetime import UTC, datetime

    from app.documentos.pdf import PAGE_WIDTH
    from app.modules.cupones.documento import documento_pdf
    from app.modules.cupones.repositorio import Cupon

    codigo = "CUP-2026-ABCDEF-0000001"
    pdf = documento_pdf(Cupon(codigo, 100, "Vigente", datetime.now(UTC)))

    size = float(
        re.search(rb"/F2 ([\d.]+) Tf [\d.]+ [\d.]+ Td \(%s\)" % codigo.encode(), pdf).group(1)
    )
    assert size < 54
    from app.documentos.pdf import text_width

    assert 56 + 28 + text_width(codigo, size, bold=True) < PAGE_WIDTH - 56


def test_un_codigo_que_no_entra_en_un_qr_igual_da_un_pdf_valido():
    from datetime import UTC, datetime

    from app.modules.cupones.documento import documento_pdf
    from app.modules.cupones.repositorio import Cupon

    pdf = documento_pdf(Cupon("X" * (qr.MAX_BYTES + 1), 10, "Vigente", datetime.now(UTC)))

    assert _structure_is_valid(pdf)
    assert b"Escanea" not in pdf  # no QR, no caption


def test_el_pdf_del_cupon_sigue_diciendo_codigo_dos_puntos_para_poder_adjuntarlo():
    from datetime import UTC, datetime

    from app.modules.cupones.documento import documento_pdf
    from app.modules.cupones.repositorio import Cupon
    from app.modules.presupuesto_pago.paciente import CODIGO_EN_EL_PDF

    pdf = documento_pdf(Cupon("CUP-0007", 35, "Vigente", datetime.now(UTC)))

    assert CODIGO_EN_EL_PDF.search(pdf).group(1) == b"CUP-0007"
