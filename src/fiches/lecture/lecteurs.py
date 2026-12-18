"""Lecteurs : API Claude, ou fichiers de réponses (tests, lecture humaine).

Chaque réponse est validée (schéma JSON + identifiants attendus) avant usage.
Une réponse non conforme n'est jamais « réparée » : elle est rejetée.
"""
from __future__ import annotations

import base64
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import jsonschema

from fiches.lecture import prompts
from fiches.lecture.demandes import DemandeA, DemandeB


@dataclass(frozen=True)
class Lecture:
    brut: str | None
    alternative: str | None
    lisible: bool


class ReponseInvalide(Exception):
    pass


def valider_reponse(data: dict, schema: dict, cle: str, attendus: list) -> dict:
    try:
        jsonschema.validate(data, schema)
    except jsonschema.ValidationError as e:
        raise ReponseInvalide(f"schéma non respecté : {e.message}") from e
    vus = [c[cle] for c in data["cases"]]
    if len(vus) != len(set(vus)):
        raise ReponseInvalide("identifiant en double dans la réponse")
    if set(vus) != set(attendus):
        manquants, en_trop = set(attendus) - set(vus), set(vus) - set(attendus)
        raise ReponseInvalide(f"identifiants manquants {sorted(manquants)} / inattendus {sorted(en_trop)}")
    return {c[cle]: Lecture(c["brut"], c["alternative"], c["lisible"]) for c in data["cases"]}


class Lecteur(Protocol):
    nom: str

    def lire_a(self, d: DemandeA) -> dict[str, Lecture] | None: ...
    def lire_b(self, d: DemandeB) -> dict[int, Lecture] | None: ...


def _lire_fichier(dossier: Path) -> dict | None:
    f = dossier / "reponse.json"
    if not f.exists():
        return None
    data = json.loads(f.read_text(encoding="utf-8"))
    data.pop("_meta", None)
    return data


class LecteurFichiers:
    """Lit les réponses déposées dans lectures/{A,B}/bN/reponse.json. None si absente."""
    nom = "fichiers"

    def lire_a(self, d: DemandeA):
        data = _lire_fichier(d.dossier)
        return None if data is None else valider_reponse(data, prompts.SCHEMA_A, "id", d.ids)

    def lire_b(self, d: DemandeB):
        data = _lire_fichier(d.dossier)
        return None if data is None else valider_reponse(data, prompts.SCHEMA_B, "numero", d.numeros)


def _image(chemin: Path) -> dict:
    return {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                        "data": base64.standard_b64encode(chemin.read_bytes()).decode()}}


class LecteurClaude:
    """Appelle l'API Claude (vision + sortie JSON imposée). Les réponses sont enregistrées
    dans reponse.json : un second passage ne refacture pas les lectures déjà faites."""
    nom = "api"

    def __init__(self, config: dict, client=None):
        self.cfg = config["lecture"]
        if client is None:
            import anthropic
            client = anthropic.Anthropic()
        self.client = client

    def _appeler(self, contenu: list[dict], schema: dict) -> tuple[dict, dict]:
        params = dict(
            model=self.cfg["modele"],
            max_tokens=self.cfg["max_tokens"],
            system=prompts.SYSTEME,
            messages=[{"role": "user", "content": contenu}],
            output_config={"effort": self.cfg["effort"],
                           "format": {"type": "json_schema", "schema": schema}},
        )
        if self.cfg.get("repli_si_refus"):
            rep = self.client.beta.messages.create(**params, betas=["server-side-fallback-2026-07-01"],
                                                   fallbacks="default")
        else:
            rep = self.client.messages.create(**params)
        meta = {"modele": getattr(rep, "model", None), "stop_reason": rep.stop_reason,
                "request_id": getattr(rep, "_request_id", None)}
        if rep.stop_reason == "refusal":
            raise ReponseInvalide("le modèle a refusé la requête")
        if rep.stop_reason == "max_tokens":
            raise ReponseInvalide("réponse tronquée (max_tokens atteint)")
        texte = next((b.text for b in rep.content if b.type == "text"), None)
        if texte is None:
            raise ReponseInvalide("aucun texte dans la réponse")
        try:
            return json.loads(texte), meta
        except json.JSONDecodeError as e:
            raise ReponseInvalide("JSON invalide") from e

    def _enregistrer(self, dossier: Path, data: dict, meta: dict) -> None:
        (dossier / "reponse.json").write_text(json.dumps({**data, "_meta": meta}, ensure_ascii=False, indent=1),
                                              encoding="utf-8")

    def lire_a(self, d: DemandeA):
        data = _lire_fichier(d.dossier)
        if data is None:
            data, meta = self._appeler([_image(d.dossier / "image.png"), {"type": "text", "text": d.consigne}],
                                       prompts.SCHEMA_A)
            lectures = valider_reponse(data, prompts.SCHEMA_A, "id", d.ids)
            self._enregistrer(d.dossier, data, meta)
            return lectures
        return valider_reponse(data, prompts.SCHEMA_A, "id", d.ids)

    def lire_b(self, d: DemandeB):
        data = _lire_fichier(d.dossier)
        if data is None:
            contenu: list[dict] = []
            for n in d.numeros:
                contenu += [{"type": "text", "text": f"Image n{n} ({d.types[n]}) :"},
                            _image(d.dossier / f"{n:02d}.png")]
            contenu.append({"type": "text", "text": d.consigne})
            data, meta = self._appeler(contenu, prompts.SCHEMA_B)
            lectures = valider_reponse(data, prompts.SCHEMA_B, "numero", d.numeros)
            self._enregistrer(d.dossier, data, meta)
            return lectures
        return valider_reponse(data, prompts.SCHEMA_B, "numero", d.numeros)
