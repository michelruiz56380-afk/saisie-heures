"""Découpage : coordonnées et captures de chaque case, de chaque ligne de jour,
des zones d'en-tête et de signature."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

from fiches.gabarit import Gabarit
from fiches.image.encre import Encreur
from fiches.image.grille import Bloc, ResultatGrille
from fiches.regles.calendrier import date_de_ligne, libelle_date

Rect = tuple[float, float, float, float]  # x0, y0, x1, y1 (pixels, page redressée)


@dataclass
class Zone:
    id: str                    # ex. "b2l4.matin_fin", "b2.total_semaine", "entete.salarie"
    type: str                  # matin_debut ... total_semaine, date, signature_salarie, entreprise...
    rect: Rect                 # la case elle-même, entre les traits
    rect_capture: Rect         # la case + marge : c'est l'image montrée ET lue
    bloc: int | None = None
    ligne: int | None = None
    date: str | None = None    # AAAA-MM-JJ attendue d'après le calendrier
    libelle_date: str | None = None
    actif: bool = True         # False : ligne hors du mois
    lecture: str = "ia"        # ia | aucune | mesure_encre | argument_cli
    encre_px: int = 0
    encre_part: float = 0.0
    encre_touche_bord: bool = False
    deborde: bool = False      # l'écriture sort nettement de la case
    vide: bool | None = None   # True : aucune encre -> « Vide » sans IA
    signature: str | None = None  # presente | absente | incertaine (zones de signature)
    capture: str | None = None
    capture_ligne: str | None = None
    avertissements: list[str] = field(default_factory=list)


def image_cadree(gris: np.ndarray, z: "Zone") -> np.ndarray:
    """Capture de la case, la case elle-même encadrée en rouge (2 px)."""
    cx0, cy0, cx1, cy1 = (int(round(v)) for v in z.rect_capture)
    img = cv2.cvtColor(gris[cy0:cy1, cx0:cx1], cv2.COLOR_GRAY2BGR)
    x0, y0, x1, y1 = (int(round(v)) for v in z.rect)
    cv2.rectangle(img, (x0 - cx0, y0 - cy0), (x1 - cx0, y1 - cy0), (0, 0, 230), 2)
    return img


def _marge(r: Rect, mx: float, my: float, w: int, h: int) -> Rect:
    x0, y0, x1, y1 = r
    dx, dy = (x1 - x0) * mx, (y1 - y0) * my
    return (max(0.0, x0 - dx), max(0.0, y0 - dy), min(float(w), x1 + dx), min(float(h), y1 + dy))


def _ecrire(img: np.ndarray, r: Rect, chemin: Path) -> None:
    x0, y0, x1, y1 = (int(round(v)) for v in r)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(chemin), img[y0:y1, x0:x1])


def decouper(gris: np.ndarray, grille: ResultatGrille, gabarit: Gabarit, annee: int, mois: int,
             dossier: Path | None) -> list[Zone]:
    """Construit toutes les zones. Si `dossier` est donné, enregistre les captures (PNG)
    sous dossier/captures/... avec des chemins relatifs à `dossier`."""
    h_img, w_img = gris.shape
    dec, det = gabarit.decoupage, gabarit.detection
    mx, my = dec["marge_case_horizontale"], dec["marge_case_verticale"]
    seuil_vide = det["case_vide_max_encre"]
    encreur = Encreur(gris, det["case_vide_min_composante_px"])
    ancrage = gabarit.donnees["calendrier"]["ancrage"]
    zones: list[Zone] = []

    def mesurer(z: Zone) -> None:
        m = encreur.mesurer(*z.rect)
        z.encre_px, z.encre_part, z.encre_touche_bord = m.pixels, round(m.part, 5), m.touche_bord
        z.vide = m.part <= seuil_vide
        z.deborde = (not z.vide) and encreur.deborde(*z.rect)

    def enregistrer(z: Zone, sous_dossier: str) -> None:
        if dossier is not None:
            rel = Path("captures") / sous_dossier / f"{z.id}.png"
            if sous_dossier == "cases":
                # Case encadrée en rouge : exactement l'image lue en B et montrée à l'opérateur.
                (dossier / rel).parent.mkdir(parents=True, exist_ok=True)
                cv2.imwrite(str(dossier / rel), image_cadree(gris, z))
            else:
                _ecrire(gris, z.rect_capture, dossier / rel)
            z.capture = str(rel)

    for bloc in grille.blocs:
        zones += _zones_bloc(bloc, gabarit, annee, mois, ancrage, w_img, h_img, mx, my,
                             mesurer, enregistrer, gris, dossier)

    if grille.entete is not None and grille.blocs and grille.blocs[0].numero == 1:
        zones += _zones_entete(grille, w_img, h_img, enregistrer)
    return zones


def _zones_bloc(bloc: Bloc, gabarit: Gabarit, annee, mois, ancrage, w_img, h_img, mx, my,
                mesurer, enregistrer, gris, dossier) -> list[Zone]:
    x, ys, b = bloc.x, bloc.y_lignes, bloc.numero
    dec = gabarit.decoupage
    res: list[Zone] = []
    largeur_bloc = x["signature_d"] - x["date_g"]
    bloc_actif = False
    for l in range(1, gabarit.lignes_jours + 1):
        y0, y1 = ys[l - 1], ys[l]
        d = date_de_ligne(annee, mois, b, l, ancrage)
        bloc_actif |= d is not None
        # Capture de la ligne entière du jour (de la colonne Jour au total journalier).
        rect_ligne = (max(0.0, x["date_g"] - dec["ligne_jour_debord_gauche"] * largeur_bloc), y0,
                      x["total_d"], y1)
        rect_ligne = _marge(rect_ligne, 0.0, dec["ligne_jour_marge_verticale"], w_img, h_img)
        chemin_ligne = None
        if dossier is not None:
            chemin_ligne = str(Path("captures") / "lignes" / f"b{b}l{l}.png")
            _ecrire(gris, rect_ligne, dossier / chemin_ligne)
        for col in gabarit.colonnes:
            rect = (x[col["de"]], y0, x[col["a"]], y1)
            z = Zone(id=f"b{b}l{l}.{col['id']}", type=col["id"], rect=rect,
                     rect_capture=_marge(rect, mx, my, w_img, h_img), bloc=b, ligne=l,
                     date=d.isoformat() if d else None, libelle_date=libelle_date(d) if d else None,
                     actif=d is not None, lecture=col["lecture"], capture_ligne=chemin_ligne)
            mesurer(z)
            if not z.actif and not z.vide:
                z.avertissements.append("encre sur une ligne hors du mois")
            enregistrer(z, "cases")
            res.append(z)

    ts = gabarit.total_semaine
    rect = (x[ts["de"]], ys[-1], x[ts["a"]], bloc.y_total_semaine_bas)
    z = Zone(id=f"b{b}.total_semaine", type="total_semaine", rect=rect,
             rect_capture=_marge(rect, mx, my, w_img, h_img), bloc=b, actif=bloc_actif, lecture=ts["lecture"])
    mesurer(z)
    enregistrer(z, "cases")
    res.append(z)

    sig = gabarit.signatures
    det_sig = {"presente": gabarit.detection["signature_presente_min_encre"],
               "absente": gabarit.detection["signature_absente_max_encre"]}
    for zs in sig["zones"]:
        la, lb = zs["lignes"]
        rect = (x[sig["de"]], ys[la - 1], x[sig["a"]], ys[lb])
        z = Zone(id=f"b{b}.{zs['id']}", type=zs["id"], rect=rect, rect_capture=rect, bloc=b,
                 actif=bloc_actif, lecture=sig["lecture"])
        mesurer(z)
        z.vide = None
        if z.encre_part >= det_sig["presente"]:
            z.signature = "presente"
        elif z.encre_part <= det_sig["absente"]:
            z.signature = "absente"
        else:
            z.signature = "incertaine"
        enregistrer(z, "signatures")
        res.append(z)
    return res


def _zones_entete(grille: ResultatGrille, w_img, h_img, enregistrer) -> list[Zone]:
    b1, (y_haut, y_mil, y_bas) = grille.blocs[0], grille.entete.y_traits
    x = b1.x
    h = b1.hauteur_ligne
    defs = [
        ("entreprise", (0.0, y_mil, x["aprem_g"], y_bas)),
        ("salarie", (x["total_g"], y_mil, x["signature_d"], y_bas)),
        ("mois", (0.0, max(0.0, y_haut - 3 * h), x["signature_d"], y_haut)),
    ]
    res = []
    for nom, rect in defs:
        z = Zone(id=f"entete.{nom}", type=nom, rect=rect, rect_capture=_marge(rect, 0.02, 0.15, w_img, h_img),
                 lecture="argument_cli")
        enregistrer(z, "entete")
        res.append(z)
    return res
