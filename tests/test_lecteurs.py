"""Lecteurs : validation stricte des réponses, et construction de la requête API (faux client, sans clé)."""
import json
from types import SimpleNamespace

import pytest

from fiches.lecture import prompts
from fiches.lecture.demandes import DemandeA, DemandeB
from fiches.lecture.lecteurs import LecteurClaude, LecteurFichiers, ReponseInvalide, valider_reponse

CFG = {"lecture": {"modele": "claude-opus-5-5", "effort": "high", "max_tokens": 16000, "repli_si_refus": True}}


def test_reponse_valide():
    r = valider_reponse({"cases": [{"id": "x", "brut": "7h", "alternative": None, "lisible": True}]},
                        prompts.SCHEMA_A, "id", ["x"])
    assert r["x"].brut == "7h"


@pytest.mark.parametrize("cases,attendus", [
    ([{"id": "x", "brut": "7h", "alternative": None, "lisible": True}], ["x", "y"]),          # manquant
    ([{"id": "x", "brut": "7h", "alternative": None, "lisible": True}] * 2, ["x"]),            # doublon
    ([{"id": "x", "brut": "7h", "lisible": True}], ["x"]),                                     # clé manquante
    ([{"id": "x", "brut": "7h", "alternative": None, "lisible": True, "confiance": 0.9}], ["x"]),  # clé en trop
])
def test_reponses_rejetees(cases, attendus):
    with pytest.raises(ReponseInvalide):
        valider_reponse({"cases": cases}, prompts.SCHEMA_A, "id", attendus)


def test_lecteur_fichiers_absent_puis_present(tmp_path):
    d = DemandeA(1, tmp_path, ["b1l3.date"], "consigne")
    assert LecteurFichiers().lire_a(d) is None
    (tmp_path / "reponse.json").write_text(json.dumps(
        {"cases": [{"id": "b1l3.date", "brut": "1", "alternative": "7", "lisible": True}], "_meta": {}}))
    assert LecteurFichiers().lire_a(d)["b1l3.date"].alternative == "7"


class FauxClient:
    def __init__(self, texte, stop="end_turn"):
        self.appels = []
        rep = SimpleNamespace(content=[SimpleNamespace(type="text", text=texte)], stop_reason=stop,
                              model="claude-opus-5-5", _request_id="req_test")
        creer = lambda **kw: (self.appels.append(kw), rep)[1]  # noqa: E731
        self.messages = SimpleNamespace(create=creer)
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=creer))


def _png(d, nom):
    import cv2
    import numpy as np
    cv2.imwrite(str(d / nom), np.full((20, 40), 255, np.uint8))


def test_requete_api_lecture_b(tmp_path):
    for n in (1, 2):
        _png(tmp_path, f"{n:02d}.png")
    client = FauxClient(json.dumps({"cases": [
        {"numero": 1, "brut": "7h", "alternative": None, "lisible": True},
        {"numero": 2, "brut": None, "alternative": None, "lisible": False}]}))
    d = DemandeB(1, tmp_path, [1, 2], {1: "heure", 2: "heure"}, "consigne B")
    r = LecteurClaude(CFG, client).lire_b(d)
    assert r[1].brut == "7h" and r[2].lisible is False
    kw = client.appels[0]
    assert kw["model"] == "claude-opus-5-5"
    assert "temperature" not in kw                       # refusé par les modèles actuels
    assert kw["output_config"]["format"]["schema"] == prompts.SCHEMA_B
    assert kw["fallbacks"] == "default"
    images = [b for b in kw["messages"][0]["content"] if b["type"] == "image"]
    assert len(images) == 2
    # la réponse est mise en cache : pas de second appel facturé
    LecteurClaude(CFG, client).lire_b(d)
    assert len(client.appels) == 1


@pytest.mark.parametrize("texte,stop", [("pas du json", "end_turn"), ("{}", "refusal"), ('{"cases": []', "max_tokens")])
def test_requete_api_reponse_rejetee(tmp_path, texte, stop):
    _png(tmp_path, "image.png")
    d = DemandeA(1, tmp_path, ["b1l3.date"], "consigne")
    with pytest.raises(ReponseInvalide):
        LecteurClaude(CFG, FauxClient(texte, stop)).lire_a(d)
    assert not (tmp_path / "reponse.json").exists()
