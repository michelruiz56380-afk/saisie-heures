from fiches.regles.recalcul import recalculer, valeur_de_texte


def _ligne(l, valeurs, bloc=1):
    types = ["matin_debut", "matin_fin", "aprem_debut", "aprem_fin", "total_jour"]
    return [{"type": t, "bloc": bloc, "ligne": l, "date": None, "valeur_courante": v} for t, v in zip(types, valeurs)]


def test_valeur_de_texte():
    assert valeur_de_texte("matin_debut", "08:00").minutes == 480
    assert valeur_de_texte("matin_debut", "Vide").etat == "vide"
    assert valeur_de_texte("matin_debut", "Repos").etat == "repos"
    assert valeur_de_texte("total_jour", "6:30").minutes == 390
    assert valeur_de_texte("matin_debut", None).etat == "illisible"


def test_jour_coherent_et_incoherent():
    r = recalculer(_ligne(1, ["08:00", "12:00", "14:00", "18:00", "8:00"]) +
                   _ligne(2, ["08:00", "11:00", "14:00", "18:00", "8:00"]))
    assert [(x["duree_minutes"], x["c2"]) for x in r["lignes"]] == [(480, "ok"), (420, "echec")]
    assert r["mois"] == "15:00"


def test_valeur_inconnue_rend_le_jour_non_calculable():
    r = recalculer(_ligne(1, ["08:00", None, "Vide", "Vide", "Vide"]))
    assert r["lignes"][0]["duree_minutes"] is None and r["mois_minutes"] is None
    assert r["jours_non_calculables"] == 1


def test_total_jour_inconnu():
    r = recalculer(_ligne(1, ["08:00", "12:00", "Vide", "Vide", None]))
    assert r["lignes"][0]["c2"] == "inconnu" and r["lignes"][0]["duree_minutes"] == 240


def test_repos_et_anomalies():
    r = recalculer(_ligne(1, ["Repos", "Repos", "Repos", "Repos", "Vide"]) +
                   _ligne(2, ["Repos", "12:00", "Vide", "Vide", "Vide"]) +
                   _ligne(3, ["12:00", "08:00", "Vide", "Vide", "Vide"]) +
                   _ligne(4, ["08:00", "Vide", "Vide", "Vide", "Vide"]))
    assert r["lignes"][0]["duree_minutes"] == 0
    assert [x["probleme"] for x in r["lignes"][1:]] == [
        "« Repos » et des horaires sur la même ligne", "heure de fin antérieure ou égale au début",
        "plage horaire incomplète"]


def test_semaine():
    ts = [{"type": "total_semaine", "bloc": 1, "ligne": None, "date": None, "valeur_courante": "8:00"}]
    r = recalculer(_ligne(1, ["08:00", "12:00", "14:00", "18:00", "Vide"]) + ts)
    assert r["semaines"][0]["c3"] == "ok"
    r = recalculer(_ligne(1, ["08:00", "12:00", "14:00", "17:00", "Vide"]) + ts)
    assert r["semaines"][0]["c3"] == "echec"
    r = recalculer(_ligne(1, ["08:00", "12:00", "14:00", "17:00", "Vide"]) +
                   [{**ts[0], "valeur_courante": None}])
    assert r["semaines"][0]["c3"] == "non_evaluable"
