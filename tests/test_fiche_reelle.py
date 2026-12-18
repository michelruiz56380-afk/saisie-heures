"""Fiche réelle de juillet 2026 (tests/fixtures). Valeurs vérifiées visuellement."""
from pathlib import Path

import pytest

from fiches.circuit import traiter_document

FIXTURE = Path(__file__).parent / "fixtures" / "fiche_2026-07.pdf"
pytestmark = pytest.mark.skipif(not FIXTURE.exists(), reason="fixture absente")


@pytest.fixture(scope="module")
def resultat(gabarit, tmp_path_factory):
    return traiter_document(FIXTURE, gabarit, "2026-07", tmp_path_factory.mktemp("sorties"))


def test_deux_pages_reconnues(resultat):
    assert [p["statut"] for p in resultat["_pages"]] == ["grille_reconnue", "grille_reconnue"]
    for p in resultat["_pages"]:
        assert len(p["blocs"]) == 6
        assert p["image"]["source"] == "image_native"
        assert -1.2 < p["image"]["angle_redressement"] < -0.7


def test_186_cases_actives(resultat):
    for p in resultat["_pages"]:
        actives = [z for z in p["zones"] if z["ligne"] and z["actif"]]
        assert len(actives) == 186


def test_signatures(resultat):
    sig = {p["page"]: {z["id"]: z["signature"] for z in p["zones"] if z["type"].startswith("signature")}
           for p in resultat["_pages"]}
    for page in (1, 2):
        assert all(sig[page][f"b{b}.signature_employeur"] == "absente" for b in range(1, 6))
    assert sig[1]["b4.signature_salarie"] == "presente"
    assert sig[2]["b4.signature_salarie"] == "absente"     # semaine 4 non signée, page 2


def test_cases_connues(resultat):
    z = {zz["id"]: zz for zz in resultat["_pages"][1]["zones"]}
    # Page 2 : jeudi 2 juillet, 7h -> 13h30, total 6h30 ; après-midi vide.
    for cid in ("b1l4.date", "b1l4.matin_debut", "b1l4.matin_fin", "b1l4.total_jour"):
        assert z[cid]["vide"] is False, cid
    for cid in ("b1l4.aprem_debut", "b1l4.aprem_fin"):
        assert z[cid]["vide"] is True, cid
    # Vendredi 10 : après-midi 15h30 -> 19h30
    assert z["b2l5.aprem_debut"]["vide"] is False and z["b2l5.aprem_fin"]["vide"] is False
    assert z["b1.total_semaine"]["vide"] is False


def test_captures_ecrites(resultat):
    d = Path(resultat["dossier"]) / "page_01"
    assert (d / "controle_grille.png").exists()
    assert (d / "captures" / "cases" / "b1l3.matin_debut.png").exists()
    assert (d / "captures" / "lignes" / "b1l3.png").exists()
