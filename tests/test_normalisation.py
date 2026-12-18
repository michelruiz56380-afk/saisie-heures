import pytest

from fiches.regles.normalisation import (fragment_de_repos, normaliser, normaliser_date, normaliser_duree,
                                         normaliser_heure)


@pytest.mark.parametrize("brut,attendu", [
    ("5h", "05:00"), ("5h00", "05:00"), ("5:00", "05:00"), ("05h", "05:00"),
    ("13h30", "13:30"), ("13.30", "13:30"), ("13:30", "13:30"), ("13 h 30", "13:30"),
    ("7H", "07:00"), ("7", "07:00"), ("0h", "00:00"), ("23h59", "23:59"),
])
def test_heures_spec(brut, attendu):
    v = normaliser_heure(brut)
    assert v.etat == "ok" and v.texte == attendu


@pytest.mark.parametrize("brut", ["Repos", "repos", "R", "r", "REPOS", "Repo", "rep", "Repos."])
def test_repos(brut):
    assert normaliser_heure(brut).texte == "Repos"


@pytest.mark.parametrize("brut", ["", "  ", "-", "–", "—", None])
def test_vide(brut):
    v = normaliser_heure(brut)
    assert v.etat == "vide" and v.texte == "Vide"


@pytest.mark.parametrize("brut", ["25:00", "24h", "12h75", "13h3", "1330", "midi", "7h-13h", "s", "abc"])
def test_heures_invalides_jamais_corrigees(brut):
    v = normaliser_heure(brut)
    assert v.etat == "invalide" and v.texte is None and v.motif


@pytest.mark.parametrize("brut,minutes", [
    ("6h30", 390), ("4h", 240), ("19h30", 1170), ("6,5", 390), ("6.30", 390), ("6:30", 390),
    ("27h30", 1650), ("7", 420), ("6,25", 375),
])
def test_durees(brut, minutes):
    v = normaliser_duree(brut)
    assert v.etat == "ok" and v.minutes == minutes


def test_duree_spec_6h30_vaut_6_5_heures():
    assert normaliser_duree("6h30").minutes / 60 == 6.5


@pytest.mark.parametrize("brut", ["6h75", "6,333", "six heures", "6h3"])
def test_durees_invalides(brut):
    assert normaliser_duree(brut).etat == "invalide"


def test_duree_repos_et_vide():
    assert normaliser_duree("Repos").etat == "repos"
    assert normaliser_duree("").etat == "vide"


@pytest.mark.parametrize("brut,jour", [("1", 1), ("12", 12), ("31", 31), ("02/07", 2), ("2/7/2026", 2)])
def test_dates(brut, jour):
    v = normaliser_date(brut)
    assert v.etat == "ok" and v.minutes == jour


@pytest.mark.parametrize("brut", ["0", "32", "1er", "lundi"])
def test_dates_invalides(brut):
    assert normaliser_date(brut).etat == "invalide"


def test_illisible_prime_sur_tout():
    v = normaliser("matin_debut", "7h", lisible=False)
    assert v.etat == "illisible" and not v.exploitable


@pytest.mark.parametrize("brut,attendu", [("s", True), ("os", True), ("pos", True), ("S", True),
                                          ("x", False), ("7h", False), ("", False), (None, False), ("repos", False)])
def test_fragment_de_repos(brut, attendu):
    assert fragment_de_repos(brut) is attendu
