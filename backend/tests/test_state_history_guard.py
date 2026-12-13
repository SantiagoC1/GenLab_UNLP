import re
from pathlib import Path

APP = Path(__file__).parent.parent / "app"
ALLOWED = APP / "modules" / "consulta_medica" / "repository.py"
UPDATES_STUDIES = re.compile(r'table\("studies"\)\s*\.(update|upsert)\(')


def test_only_change_study_state_updates_the_studies_table():
    """Si otro módulo actualiza `studies`, el cambio no queda en el historial."""
    offenders = [
        str(path.relative_to(APP))
        for path in APP.rglob("*.py")
        if path != ALLOWED and UPDATES_STUDIES.search(path.read_text(encoding="utf-8"))
    ]

    assert offenders == []
