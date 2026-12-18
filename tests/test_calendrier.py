from datetime import date

import pytest

from fiches.regles.calendrier import date_de_ligne, libelle_date, lire_mois


def test_juillet_2026_semaine_civile():
    # Le 1er juillet 2026 est un mercredi : bloc 1, ligne 3 (vérifié sur la fiche réelle).
    assert date_de_ligne(2026, 7, 1, 1) is None
    assert date_de_ligne(2026, 7, 1, 2) is None
    assert date_de_ligne(2026, 7, 1, 3) == date(2026, 7, 1)
    assert date_de_ligne(2026, 7, 1, 4) == date(2026, 7, 2)
    assert date_de_ligne(2026, 7, 5, 5) == date(2026, 7, 31)
    assert date_de_ligne(2026, 7, 5, 6) is None
    assert all(date_de_ligne(2026, 7, 6, l) is None for l in range(1, 8))


def test_31_jours_actifs_en_juillet():
    actifs = [date_de_ligne(2026, 7, b, l) for b in range(1, 7) for l in range(1, 8)]
    actifs = [d for d in actifs if d]
    assert len(actifs) == 31 and len(set(actifs)) == 31


def test_mois_sur_six_semaines():
    # Août 2026 : 1er = samedi, 31 = lundi -> 6 blocs utilisés.
    assert date_de_ligne(2026, 8, 1, 6) == date(2026, 8, 1)
    assert date_de_ligne(2026, 8, 6, 1) == date(2026, 8, 31)


def test_fevrier_bissextile():
    actifs = [d for b in range(1, 7) for l in range(1, 8) if (d := date_de_ligne(2028, 2, b, l))]
    assert len(actifs) == 29


def test_ancrage_premier_du_mois():
    assert date_de_ligne(2026, 7, 1, 1, "premier_du_mois") == date(2026, 7, 1)


def test_libelle():
    assert libelle_date(date(2026, 7, 2)) == "jeudi 2 juillet 2026"


@pytest.mark.parametrize("txt", ["2026-13", "juillet", "2026/07", ""])
def test_mois_invalide(txt):
    with pytest.raises(ValueError):
        lire_mois(txt)
