"""The GenLab look of the PDFs: helper blocks, text fitting and every generated document."""

import re
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from app.documentos import brand
from app.documentos.pdf import text_width, wrap_text
from app.modules.cupones.documento import documento_pdf
from app.modules.cupones.repositorio import Cupon
from app.modules.presupuesto_pago.paciente import CODIGO_EN_EL_PDF
from app.modules.turnos import documentos as turnos_documentos
from app.modules.turnos.reglas import ARG

TEXT_OPERATION = re.compile(rb"/F([12]) ([\d.]+) Tf ([\d.]+) ([\d.]+) Td \((.*?)\) Tj ET")
LONG_NAME = "maría de los ángeles ñandú-peñalosa de la cruz y fernández de kirchner"
LONG_LAB = "Laboratorio de extracción Ciudad Autónoma de Buenos Aires " * 2
LONG_ADDRESS = "Avenida Presidente Roque Sáenz Peña 1234, piso 5, oficina 12, " * 3


def texts(pdf: bytes) -> list[tuple[float, float, bool, str]]:
    """(x, size, bold, text) of every text operation of the page."""
    found = []
    for bold, size, x, _y, raw in TEXT_OPERATION.findall(pdf):
        text = raw.replace(b"\\(", b"(").replace(b"\\)", b")").replace(b"\\\\", b"\\")
        found.append((float(x), float(size), bold == b"2", text.decode("cp1252")))
    return found


def plain_text(pdf: bytes) -> str:
    return " ".join(text for *_, text in texts(pdf))


def assert_is_a_valid_pdf(pdf: bytes) -> None:
    startxref = int(re.search(rb"startxref\n(\d+)", pdf).group(1))
    entries = re.findall(rb"(\d{10}) 00000 n", pdf)
    assert pdf.startswith(b"%PDF-1.4") and pdf.rstrip().endswith(b"%%EOF")
    assert pdf[startxref : startxref + 4] == b"xref"
    for number, offset in enumerate(entries, start=1):
        assert pdf[int(offset) :].startswith(b"%d 0 obj" % number)


def assert_inside_the_margins(pdf: bytes) -> None:
    for x, size, bold, text in texts(pdf):
        assert x >= 0
        assert x + text_width(text, size, bold) <= brand.RIGHT + 0.5, text


def a_study(name: str = "joel martinez") -> SimpleNamespace:
    return SimpleNamespace(id=4, paciente=name, dni="40123456")


def an_appointment() -> SimpleNamespace:
    return SimpleNamespace(inicio=datetime(2026, 11, 3, 9, 5, tzinfo=ARG))


def a_lab(
    name: str = "Laboratorio de extracción Buenos Aires 1", address: str = "Av. San Martín 100"
):
    return SimpleNamespace(nombre=name, direccion=address)


# --- text -------------------------------------------------------------------------------------


def test_the_width_uses_the_real_helvetica_metrics():
    # 722 + 556 + 556 + 556 + 556 thousandths of an em for "Hello"? No: H 722, e 556, l 222 x2, o 556.
    assert text_width("Hello", 1000) == pytest.approx(722 + 556 + 222 + 222 + 556)
    assert text_width("Hello", 10, bold=True) == pytest.approx((722 + 556 + 278 + 278 + 611) / 100)
    assert text_width("ñandú", 1000) == text_width("nandu", 1000)


def test_wrapped_text_fits_its_width_even_with_a_word_wider_than_the_line():
    for text in (LONG_ADDRESS, "x" * 200, "una dos tres cuatro cinco", ""):
        for line in wrap_text(text, 12, 120, bold=True):
            assert text_width(line, 12, bold=True) <= 120
    assert wrap_text("a b", 12, 300) == ["a b"]
    assert wrap_text("a\nb", 12, 300) == ["a", "b"]


def test_a_name_is_capitalized_and_keeps_its_particles():
    assert brand.title_case_name("joel martinez") == "Joel Martinez"
    assert brand.title_case_name("  LUCÍA   fernández ") == "Lucía Fernández"
    assert brand.title_case_name(LONG_NAME).startswith("María de los Ángeles Ñandú-Peñalosa de la")
    assert brand.title_case_name("o'brien") == "O'Brien"
    assert brand.title_case_name("") == ""


def test_dates_are_dd_mm_aaaa_and_times_hh_mm_in_argentine_time():
    moment = datetime(2026, 11, 3, 12, 5, tzinfo=UTC)  # 09:05 in Argentina
    assert brand.format_date(moment) == "03/11/2026"
    assert brand.format_time(moment) == "09:05"


# --- the document and its blocks ----------------------------------------------------------------


def test_a_document_has_the_header_the_footer_and_its_title():
    document = brand.Document("Orden de prueba", issued_at=datetime(2026, 12, 7, tzinfo=ARG))
    document.title_block("Título", "Subtítulo")
    pdf = document.build()

    assert_is_a_valid_pdf(pdf)
    text = plain_text(pdf)
    assert "GenLab" in text and "Orden de prueba" in text
    assert "Documento generado por GenLab" in text
    assert "Emitido el 07/12/2026 · Página 1 de 1" in text
    assert b"/Title (Orden de prueba)" in pdf


def test_every_block_draws_and_accents_and_enie_survive():
    document = brand.Document("Prueba")
    document.title_block("Áéíóú ñÑ ü ¿Qué? ¡Hola!")
    document.cards(
        brand.Card("Paciente", (brand.Field("Nombre", "Ñandú Peña"),)),
        brand.Card("Estudio", (brand.Field("Tipo", "Exoma clínico"),), highlight=True),
    )
    document.bullets("Lista", ["Uno", "Dos " * 40])
    document.table(("A", "B"), [("1", "2"), ("ñ", "ü")], (240, 243))
    document.notice("Texto del aviso", label="Aviso", tone="ok")
    document.signature_lines(("Firma:",))
    pdf = document.build()

    assert_is_a_valid_pdf(pdf)
    assert_inside_the_margins(pdf)
    text = plain_text(pdf)
    for expected in ("Áéíóú ñÑ ü ¿Qué? ¡Hola!", "Ñandú Peña", "PACIENTE", "AVISO", "Firma:"):
        assert expected in text


def test_a_table_with_too_many_rows_says_how_many_were_left_out():
    document = brand.Document("Prueba")
    document.table(("Gen", "Variante"), [(f"G{i}", "c.1A>G") for i in range(200)], (240, 243))
    pdf = document.build()

    assert_inside_the_margins(pdf)
    assert re.search(r"… y \d+ filas más", plain_text(pdf))


def test_a_document_that_does_not_fit_in_the_page_is_refused_instead_of_drawn_outside():
    document = brand.Document("Prueba")
    for _ in range(40):
        document.notice("Texto", label="Aviso")
    with pytest.raises(ValueError):
        document.build()


def test_a_very_long_value_of_a_card_is_cut_with_an_ellipsis():
    document = brand.Document("Prueba")
    document.cards(brand.Card("Turno", (brand.Field("Dirección", LONG_ADDRESS * 4, full=True),)))
    pdf = document.build()

    assert_inside_the_margins(pdf)
    assert "…" in plain_text(pdf)


# --- the documents of the platform --------------------------------------------------------------


def test_the_extraction_order_shows_the_data_well_presented():
    pdf = turnos_documentos.orden_de_extraccion(an_appointment(), a_study(), a_lab())

    assert_is_a_valid_pdf(pdf)
    assert_inside_the_margins(pdf)
    text = plain_text(pdf)
    assert "Joel Martinez" in text and "joel martinez" not in text
    assert "03/11/2026" in text and "09:05 hs" in text
    assert "Laboratorio de extracción Buenos Aires 1" in text and "Av. San Martín 100" in text
    for indicacion in turnos_documentos.INDICACIONES:
        assert indicacion in text
    assert turnos_documentos.AVISO_CANCELACION in text
    assert "Documento generado por GenLab" in text
    assert b"(" + b"\x00" not in pdf  # no stray bytes in the text operators


def test_long_names_and_addresses_wrap_inside_the_margins():
    order = turnos_documentos.orden_de_extraccion(
        an_appointment(), a_study(LONG_NAME), a_lab(LONG_LAB, LONG_ADDRESS)
    )
    consent = turnos_documentos.consentimiento_informado(a_study(LONG_NAME))

    for pdf in (order, consent):
        assert_is_a_valid_pdf(pdf)
        assert_inside_the_margins(pdf)
    assert "Ñandú-Peñalosa" in plain_text(order)


def test_the_informed_consent_keeps_its_text_and_the_lines_to_sign():
    pdf = turnos_documentos.consentimiento_informado(a_study("lucía fernández"))

    assert_is_a_valid_pdf(pdf)
    text = plain_text(pdf)
    assert "Lucía Fernández" in text
    for label in ("Firma:", "Aclaración:", "DNI:", "Fecha:"):
        assert label in text
    assert "menor de edad" in text and "no se sube a la plataforma" in text


def test_the_coupon_pdf_still_says_codigo_and_can_be_read_back_to_apply_it():
    for code in ("CUP-0007", "CUP-2026-ABCDEF-0000001"):
        pdf = documento_pdf(Cupon(code, 35, "Vigente", datetime.now(UTC)))

        assert_is_a_valid_pdf(pdf)
        assert_inside_the_margins(pdf)
        assert CODIGO_EN_EL_PDF.search(pdf).group(1) == code.encode()
        assert "Documento generado por GenLab" in plain_text(pdf)
