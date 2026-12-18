"""Chargement et validation d'un gabarit de formulaire (fichier JSON)."""
from __future__ import annotations

import json
from pathlib import Path

import jsonschema

RACINE = Path(__file__).resolve().parents[2]
SCHEMA = RACINE / "schemas" / "gabarit.schema.json"


class Gabarit:
    def __init__(self, donnees: dict):
        jsonschema.validate(donnees, json.loads(SCHEMA.read_text(encoding="utf-8")))
        self.donnees = donnees
        self.id = donnees["id"]
        self.version = donnees["version"]
        b = donnees["blocs"]
        self.nb_blocs: int = b["nombre"]
        self.lignes_jours: int = b["lignes_jours"]
        self.traits_horizontaux_matin: int = b["traits_horizontaux_colonne_matin"]
        self.colonnes: list[dict] = b["colonnes"]
        self.total_semaine: dict = b["total_semaine"]
        self.signatures: dict = b["signatures"]
        self.decoupage: dict = donnees["decoupage"]
        self.detection: dict = donnees["detection"]
        self.entete: dict = donnees["entete"]
        self._traits = {t["id"]: t for t in b["traits_verticaux"]}
        ids = set(self._traits)
        for c in self.colonnes:
            if c["de"] not in ids or c["a"] not in ids:
                raise ValueError(f"Colonne {c['id']} : trait inconnu")

    @classmethod
    def charger(cls, chemin: Path) -> "Gabarit":
        return cls(json.loads(Path(chemin).read_text(encoding="utf-8")))

    def x_rel(self, trait_id: str) -> float:
        return self._traits[trait_id]["x"]

    def traits_pleins(self) -> dict[str, float]:
        return {i: t["x"] for i, t in self._traits.items() if t["type"] == "plein"}

    def traits_pointilles(self) -> dict[str, float]:
        return {i: t["x"] for i, t in self._traits.items() if t["type"] == "pointille"}

    def voisins_pleins(self, trait_id: str) -> tuple[str, str]:
        r = self.x_rel(trait_id)
        pleins = self.traits_pleins()
        g = max((i for i in pleins if pleins[i] < r), key=pleins.get)
        d = min((i for i in pleins if pleins[i] > r), key=pleins.get)
        return g, d
