"""Contrôles C1 à C8 et statuts, sur des fiches construites à la main."""
import pytest

from fiches.image.decoupage import Zone
from fiches.lecture.lecteurs import Lecture
from fiches.regles.controles import analyser

CONFIG = {"controles": {"amplitude_max_heures": 13, "c7_ecart_minutes": 60, "c7_occurrences_min": 3}}
COLS = ["date", "matin_debut", "matin_fin", "aprem_debut", "aprem_fin", "total_jour"]
R = (0, 0, 10, 10)


def fiche(lignes: dict, total_semaine: dict | None = None, b_diff: dict | None = None, alt_a: dict | None = None):
    """lignes : {(bloc, ligne, 'AAAA-MM-JJ'): {col: brut}} ; une case absente du dict = vide (sans IA).
    total_semaine : {bloc: brut}. b_diff : {id: brut} = lecture B différente de A."""
    zones, la, lb = [], {}, {}
    for (b, l, d), vals in lignes.items():
        for col in COLS:
            zid = f"b{b}l{l}.{col}"
            brut = vals.get(col)
            zones.append(Zone(zid, col, R, R, bloc=b, ligne=l, date=d, vide=brut is None))
            if brut is not None:
                lec = Lecture(None, None, False) if brut == "?" else Lecture(brut, (alt_a or {}).get(zid), True)
                la[zid] = lec
                bb = (b_diff or {}).get(zid, brut)
                lb[zid] = Lecture(None, None, False) if bb == "?" else Lecture(bb, None, True)
    for b, brut in (total_semaine or {}).items():
        zid = f"b{b}.total_semaine"
        zones.append(Zone(zid, "total_semaine", R, R, bloc=b, vide=brut is None))
        if brut is not None:
            la[zid] = lb[zid] = Lecture(brut, None, True)
    return zones, la, lb


def run(lignes, ts=None, b_diff=None, salarie="Martin Claire", referentiel=None, alt_a=None):
    z, a, b = fiche(lignes, ts, b_diff, alt_a)
    r = analyser(z, a, b, CONFIG, salarie, referentiel)
    return r, {c.id: c for c in r.champs}


def codes(c):
    return {m["code"] for m in c.motifs}


JOUR = {"date": "2", "matin_debut": "7h", "matin_fin": "13h30", "total_jour": "6h30"}


def test_ligne_correcte_tout_vert():
    r, c = run({(1, 4, "2026-07-02"): JOUR})
    assert all(ch.statut == "vert" for ch in c.values())
    assert r.lignes[0]["duree_minutes"] == 390 and r.lignes[0]["c2"] == "ok"


def test_c1_lectures_differentes_orange():
    _, c = run({(1, 4, "2026-07-02"): JOUR}, b_diff={"b1l4.matin_fin": "11h30"})
    ch = c["b1l4.matin_fin"]
    assert ch.statut == "orange" and "C1" in codes(ch)
    assert ch.valeur.texte == "13:30" and ch.alternative == "11:30"


def test_l0_illisible_rouge():
    _, c = run({(1, 4, "2026-07-02"): {**JOUR, "matin_fin": "?"}})
    assert c["b1l4.matin_fin"].statut == "rouge" and "L0" in codes(c["b1l4.matin_fin"])


def test_c2_total_incoherent_toute_la_ligne():
    _, c = run({(1, 4, "2026-07-02"): {**JOUR, "total_jour": "6h"}})
    for col in ("matin_debut", "matin_fin", "total_jour", "aprem_debut", "aprem_fin"):
        assert "C2" in codes(c[f"b1l4.{col}"]), col
    assert "C2" not in codes(c["b1l4.date"])


def test_c3_total_semaine():
    lignes = {(1, 4, "2026-07-02"): JOUR, (1, 5, "2026-07-03"): {**JOUR, "date": "3"}}
    _, c = run(lignes, ts={1: "13h"})
    assert c["b1.total_semaine"].statut == "vert"
    _, c = run(lignes, ts={1: "12h"})
    assert "C3" in codes(c["b1.total_semaine"]) and "C3" in codes(c["b1l4.total_jour"])


def test_c4_date_incoherente_rouge():
    _, c = run({(1, 4, "2026-07-02"): {**JOUR, "date": "3"}})
    assert c["b1l4.date"].statut == "rouge" and "C4" in codes(c["b1l4.date"])


def test_c4_date_absente_sur_ligne_travaillee():
    j = dict(JOUR)
    del j["date"]
    _, c = run({(1, 4, "2026-07-02"): j})
    assert "C4" in codes(c["b1l4.date"])


@pytest.mark.parametrize("vals,detail", [
    ({"date": "2", "matin_debut": "13h", "matin_fin": "7h"}, "antérieure"),
    ({"date": "2", "matin_debut": "7h"}, "incomplète"),
    ({"date": "2", "matin_debut": "25h", "matin_fin": "13h"}, "impossible"),
    ({"date": "2", "matin_debut": "7h", "matin_fin": "13h", "aprem_debut": "12h", "aprem_fin": "15h"}, "avant la fin"),
])
def test_c5_rouge(vals, detail):
    _, c = run({(1, 4, "2026-07-02"): vals})
    rouges = [ch for ch in c.values() if "C5" in codes(ch)]
    assert rouges and all(ch.statut == "rouge" for ch in rouges)
    assert any(detail in (m["detail"] or "") for ch in rouges for m in ch.motifs)


def test_c6_amplitude():
    _, c = run({(1, 4, "2026-07-02"): {"date": "2", "matin_debut": "5h", "matin_fin": "9h",
                                       "aprem_debut": "15h", "aprem_fin": "19h"}})
    assert all("C6" in codes(c[f"b1l4.{t}"]) for t in ("matin_debut", "aprem_fin"))


def test_c7_valeur_inhabituelle():
    lignes = {(1, l, f"2026-07-{l:02d}"): {"date": str(l), "matin_debut": "7h", "matin_fin": "13h"} for l in range(1, 5)}
    lignes[(1, 5, "2026-07-05")] = {"date": "5", "matin_debut": "9h", "matin_fin": "13h"}
    _, c = run(lignes)
    assert "C7" in codes(c["b1l5.matin_debut"]) and c["b1l5.matin_debut"].statut == "orange"
    assert "C7" not in codes(c["b1l1.matin_debut"])


def test_repos_a_cheval_sur_deux_cases():
    """« Repo » en matin début, « s » qui déborde en matin fin, après-midi vide : Repos sur toute la ligne."""
    _, c = run({(1, 3, "2026-07-01"): {"date": "1", "matin_debut": "Repo", "matin_fin": "s"}},
               b_diff={"b1l3.matin_debut": "Rep"})
    for t in ("matin_debut", "matin_fin", "aprem_debut", "aprem_fin"):
        assert c[f"b1l3.{t}"].valeur.texte == "Repos", t
        assert c[f"b1l3.{t}"].statut == "vert", t


def test_repos_et_horaires_sur_la_meme_ligne():
    _, c = run({(1, 3, "2026-07-01"): {"date": "1", "matin_debut": "Repos", "aprem_debut": "15h", "aprem_fin": "19h"}})
    assert c["b1l3.aprem_debut"].statut == "rouge"


def test_fiche_sans_totaux_peut_etre_verte():
    """SPEC : sans totaux écrits, C2 et C3 sont impossibles mais la pré-validation reste permise."""
    r, c = run({(1, 4, "2026-07-02"): {"date": "2", "matin_debut": "5h", "matin_fin": "11h"}})
    assert all(ch.statut == "vert" for ch in c.values())
    assert r.lignes[0]["c2"] == "non_evaluable"


def test_c8():
    r, _ = run({(1, 4, "2026-07-02"): JOUR}, salarie=None)
    assert r.entete["c8"] == "echec"
    r, _ = run({(1, 4, "2026-07-02"): JOUR}, referentiel=None)
    assert r.entete["c8"] == "non_verifiable"
    from fiches.regles.controles import _cle_nom
    r, _ = run({(1, 4, "2026-07-02"): JOUR}, salarie="Martin Claire", referentiel={_cle_nom("MARTIN Claire")})
    assert r.entete["c8"] == "ok"
    r, _ = run({(1, 4, "2026-07-02"): JOUR}, salarie="Grejois Nicolas", referentiel={_cle_nom("Grégeois Nicolas")})
    assert r.entete["c8"] == "echec"


def test_total_mois():
    lignes = {(1, 4, "2026-07-02"): JOUR, (1, 5, "2026-07-03"): {**JOUR, "date": "3"}}
    r, _ = run(lignes)
    assert r.total_mois_minutes == 780


def test_repos_lu_par_une_seule_lecture_ne_cree_pas_de_faux_desaccord():
    """Cas réel (page 1, 8 juillet) : A lit « Repos », B ne lit pas le mot coupé.
    Les cases de l'après-midi, vides dans les deux lectures, ne doivent pas être en désaccord ;
    la case « Repos » elle-même reste rouge (lecture impossible en B)."""
    _, c = run({(1, 3, "2026-07-01"): {"date": "1", "matin_debut": "Repos"}}, b_diff={"b1l3.matin_debut": "?"})
    assert c["b1l3.matin_debut"].statut == "rouge"
    for t in ("aprem_debut", "aprem_fin", "matin_fin"):
        assert c[f"b1l3.{t}"].valeur.texte == "Repos"
        assert "C1" not in codes(c[f"b1l3.{t}"]), t


def test_alternative_ecartee_par_le_total_du_jour_reste_verte():
    """Cas réel page 2 : « 15h30, ou 13h30 » ; seul 15h30 donne le total 4h écrit."""
    _, c = run({(2, 5, "2026-07-10"): {"date": "10", "aprem_debut": "15h30", "aprem_fin": "19h30", "total_jour": "4h"}},
               alt_a={"b2l5.aprem_debut": "13h30"})
    ch = c["b2l5.aprem_debut"]
    assert ch.statut == "vert" and ch.alternatives_ecartees and "total du jour" in ch.alternatives_ecartees[0]["raison"]


def test_alternative_ecartee_par_le_calendrier():
    _, c = run({(2, 5, "2026-07-10"): {"date": "10"}}, alt_a={"b2l5.date": "16"})
    assert c["b2l5.date"].statut == "vert"


def test_alternative_non_ecartee_passe_en_orange():
    """Cas réel page 1 : « 12h, ou 13h » sans total écrit : rien ne tranche -> orange."""
    _, c = run({(2, 1, "2026-07-06"): {"date": "6", "matin_debut": "5h", "matin_fin": "12h"}},
               alt_a={"b2l1.matin_fin": "13h"})
    ch = c["b2l1.matin_fin"]
    assert ch.statut == "orange" and ch.alternative == "13:00"
    assert any("alternative plausible" in (m["detail"] or "") for m in ch.motifs)
