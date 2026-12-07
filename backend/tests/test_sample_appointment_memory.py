"""Sample appointment references in the in-memory repository."""

from datetime import UTC, datetime

from app.modules.turnos.repositorio_memoria import (
    RepositorioTurnosEnMemoria,
)


def test_memory_repository_preserves_sample_appointment_references():
    repository = RepositorioTurnosEnMemoria()

    now = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)

    first_sample = repository.registrar_muestra(
        1,
        3.5,
        now,
        appointment_id=100,
    )

    second_sample = repository.registrar_muestra(
        1,
        4.0,
        now,
        appointment_id=101,
    )

    assert first_sample.id != second_sample.id
    assert first_sample.appointment_id == 100
    assert second_sample.appointment_id == 101

    samples = repository.listar_muestras(1)

    assert len(samples) == 2

    references = {
        sample.id: sample.appointment_id
        for sample in samples
    }

    assert references[first_sample.id] == 100
    assert references[second_sample.id] == 101


def test_memory_repository_supports_samples_without_appointment():
    repository = RepositorioTurnosEnMemoria()

    now = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)

    sample = repository.registrar_muestra(
        1,
        3.5,
        now,
    )

    assert sample.appointment_id is None

    (retrieved_sample,) = repository.listar_muestras(1)

    assert retrieved_sample.id == sample.id
    assert retrieved_sample.appointment_id is None