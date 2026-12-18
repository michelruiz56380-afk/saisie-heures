import copy

import jsonschema
import pytest

from fiches.gabarit import Gabarit


def test_gabarit_valide(gabarit):
    assert gabarit.nb_blocs == 6
    assert gabarit.lignes_jours == 7
    assert [c["id"] for c in gabarit.colonnes] == [
        "date", "matin_debut", "matin_fin", "aprem_debut", "aprem_fin", "total_jour"]
    assert set(gabarit.traits_pointilles()) == {"matin_milieu", "aprem_milieu"}


def test_voisins_pleins(gabarit):
    assert gabarit.voisins_pleins("matin_milieu") == ("matin_g", "aprem_g")
    assert gabarit.voisins_pleins("aprem_milieu") == ("aprem_g", "total_g")


def test_gabarit_refuse_ancrage_inconnu(gabarit):
    d = copy.deepcopy(gabarit.donnees)
    d["calendrier"]["ancrage"] = "au_hasard"
    with pytest.raises(jsonschema.ValidationError):
        Gabarit(d)


def test_gabarit_refuse_colonne_sur_trait_inconnu(gabarit):
    d = copy.deepcopy(gabarit.donnees)
    d["blocs"]["colonnes"][0]["de"] = "trait_fantome"
    with pytest.raises(ValueError):
        Gabarit(d)
