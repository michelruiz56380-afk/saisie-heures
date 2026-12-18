"""Détection de grille sur fiches synthétiques (géométrie connue au pixel près)."""
import numpy as np
import pytest

import formulaire_synthetique as fs
from fiches.image.decoupage import decouper
from fiches.image.grille import apparier_verticales, detecter_grille, fenetres_regulieres
from fiches.image.preparation import preparer


def test_fenetres_regulieres_ecarte_les_voisins():
    ys = [320, 330, 358, 386, 414, 442, 470, 498, 526, 554, 582, 620]
    f = fenetres_regulieres(ys[1:], 10, 0.2)
    assert f == [ys[1:11]]
    # 320 et 330 trop proches : la suite commençant à 320 n'est pas régulière
    assert fenetres_regulieres(ys, 10, 0.2) == [ys[1:11]]


def test_fenetres_regulieres_trait_parasite_fait_echouer():
    ys = [330, 358, 372, 386, 414, 442, 470, 498, 526, 554, 582]
    assert fenetres_regulieres(ys, 10, 0.2) == []


def test_apparier_verticales_avec_parasite(gabarit):
    pleins = gabarit.traits_pleins()
    xs = [100 + r * 1000 for r in pleins.values()] + [430.0]   # 430 : trait d'écriture
    res = apparier_verticales(xs, pleins, 0.02)
    assert res is not None and 430.0 not in res.values()


def test_apparier_verticales_trait_manquant(gabarit):
    pleins = gabarit.traits_pleins()
    xs = [100 + r * 1000 for i, r in pleins.items() if i != "total_g"]
    assert apparier_verticales(xs, pleins, 0.02) is None


def test_grille_synthetique_exacte(gabarit):
    img = fs.dessiner(gabarit)
    g = detecter_grille(img, gabarit)
    assert g.complete, g.echecs
    assert len(g.blocs) == 6 and g.entete is not None
    x = fs.positions(gabarit)
    for b in g.blocs:
        L = fs.lignes_bloc(b.numero)
        assert np.allclose(b.y_lignes, L["data"], atol=2)
        assert abs(b.y_total_semaine_bas - L["total_bas"]) <= 2
        for tid, v in b.x.items():
            assert abs(v - x[tid]) <= 3, (b.numero, tid)
        assert all(b.pointilles_mesures.values())


def test_grille_synthetique_inclinee(gabarit):
    img = fs.tourner(fs.dessiner(gabarit), 1.2)
    redresse, infos = preparer(img, est_photo=False)
    assert abs(infos["angle_redressement"] - (-1.2)) < 0.15
    g = detecter_grille(redresse, gabarit)
    assert g.complete, g.echecs


def test_trait_manquant_bloc_rouge(gabarit):
    """Un bloc dont un trait plein manque n'est jamais lu : la page est déclarée non reconnue."""
    img = fs.dessiner(gabarit, sans_trait=(3, "total_g"))
    g = detecter_grille(img, gabarit)
    assert not g.complete
    assert any("bloc" in e for e in g.echecs)


def test_page_blanche(gabarit):
    g = detecter_grille(np.full((fs.H, fs.W), 255, np.uint8), gabarit)
    assert not g.complete and not g.blocs


def test_cases_vides_et_encrees(gabarit):
    textes = {(1, 4, "matin_debut"): "7h", (1, 4, "matin_fin"): "13h30", (2, 1, "total_jour"): "6h30"}
    img = fs.dessiner(gabarit, textes)
    g = detecter_grille(img, gabarit)
    zones = {z.id: z for z in decouper(img, g, gabarit, 2026, 7, None)}
    assert zones["b1l4.matin_debut"].vide is False
    assert zones["b1l4.matin_fin"].vide is False
    assert zones["b2l1.total_jour"].vide is False
    encrees = {"b1l4.matin_debut", "b1l4.matin_fin", "b2l1.total_jour"}
    for zid, z in zones.items():
        if z.ligne and zid not in encrees:
            assert z.vide, zid


def test_decoupage_complet(gabarit):
    img = fs.dessiner(gabarit)
    g = detecter_grille(img, gabarit)
    zones = decouper(img, g, gabarit, 2026, 7, None)
    cases_jours = [z for z in zones if z.ligne]
    assert len(cases_jours) == 6 * 7 * 6
    assert sum(z.actif for z in cases_jours) == 31 * 6
    assert len([z for z in zones if z.type == "total_semaine"]) == 6
    assert len([z for z in zones if z.type.startswith("signature")]) == 12
    assert {z.id for z in zones if z.id.startswith("entete.")} == {"entete.entreprise", "entete.salarie", "entete.mois"}
    z = next(z for z in zones if z.id == "b1l4.matin_fin")
    assert z.date == "2026-07-02" and z.libelle_date == "jeudi 2 juillet 2026"
    # la capture contient la case, avec sa marge
    x0, y0, x1, y1 = z.rect
    cx0, cy0, cx1, cy1 = z.rect_capture
    assert cx0 < x0 and cy0 < y0 and cx1 > x1 and cy1 > y1
