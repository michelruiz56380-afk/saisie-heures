"""Lecture de config.yaml."""
from __future__ import annotations

from pathlib import Path

import yaml

from fiches.gabarit import RACINE

CONFIG_DEFAUT = RACINE / "config.yaml"


def charger_config(chemin: Path | None = None) -> dict:
    return yaml.safe_load(Path(chemin or CONFIG_DEFAUT).read_text(encoding="utf-8"))
