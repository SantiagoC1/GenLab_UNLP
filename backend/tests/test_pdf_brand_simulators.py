"""The PDFs of the logistics and bioinformatics simulators use the GenLab layout."""

from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import pytest

from tests.test_pdf_brand import assert_inside_the_margins, assert_is_a_valid_pdf, plain_text


def test_the_ministry_permit_of_the_adapter_is_a_valid_pdf():
    from app.integrations.ministerio_salud import MinisterioSaludSimulador

    pdf = MinisterioSaludSimulador().solicitar_permiso(b"study_id,dni\n")

    assert_is_a_valid_pdf(pdf)
    assert "Permiso de ejemplo" in plain_text(pdf)


def test_the_simulated_permit_keeps_its_text_and_uses_the_layout():
    from app.modules.logistics.mock_ministry import generate_test_pdf

    pdf = generate_test_pdf(7)

    assert_is_a_valid_pdf(pdf)
    assert_inside_the_margins(pdf)
    assert "SIMULACION - Permiso de prueba - Lote 7" in plain_text(pdf)
    assert "Documento generado por GenLab" in plain_text(pdf)


def _has_a_timezone_database() -> bool:
    try:
        ZoneInfo("America/Argentina/Buenos_Aires")
    except ZoneInfoNotFoundError:
        return False
    return True


@pytest.mark.skipif(
    not _has_a_timezone_database(),
    reason="the logistics simulator needs the system time zone database (or the tzdata package)",
)
def test_the_simulated_result_keeps_its_text_and_uses_the_layout():
    from app.modules.bioinformatica.mock_service import _create_mock_pdf

    empty = _create_mock_pdf(3, [])
    with_variants = _create_mock_pdf(
        3, [{"gene": "BRCA1", "variant": "c.68_69del", "classification": "Patogénica"}]
    )

    for pdf in (empty, with_variants):
        assert_is_a_valid_pdf(pdf)
        assert_inside_the_margins(pdf)
        assert "Documento generado por GenLab" in plain_text(pdf)
    assert "GENLAB - RESULTADO SIMULADO" in plain_text(empty)
    assert "Documento ficticio - sin validez clinica" in plain_text(empty)
    assert "Sin variantes registradas" in plain_text(empty)
    assert "BRCA1" in plain_text(with_variants) and "Patogenica" in plain_text(with_variants)
