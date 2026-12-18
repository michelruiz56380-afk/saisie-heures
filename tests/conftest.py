import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from fiches.gabarit import RACINE, Gabarit  # noqa: E402


@pytest.fixture(scope="session")
def gabarit() -> Gabarit:
    return Gabarit.charger(RACINE / "gabarits" / "decompte_presence_v1.json")
