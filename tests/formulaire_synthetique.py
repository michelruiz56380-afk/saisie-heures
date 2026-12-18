"""Génère une fiche « Décompte de la durée de présence » synthétique, dessinée
d'après les proportions du gabarit, pour tester la détection sans vraie fiche."""
from __future__ import annotations

import cv2
import numpy as np

from fiches.gabarit import Gabarit

H, W = 2338, 1653
X0, LARGEUR = 120, 1180       # bord gauche de la colonne Date, largeur du bloc
PAS = 28                      # hauteur d'une ligne
HAUT_BLOC1, ECART_BLOCS = 330, 290
EP = 4                        # épaisseur des traits


def positions(gabarit: Gabarit) -> dict[str, int]:
    return {i: int(round(X0 + r * LARGEUR)) for i, r in
            {**gabarit.traits_pleins(), **gabarit.traits_pointilles()}.items()}


def lignes_bloc(b: int) -> dict:
    t = HAUT_BLOC1 + (b - 1) * ECART_BLOCS
    data = [t + 2 * PAS + k * PAS for k in range(8)]
    return {"titre": t, "sous_titres": t + PAS, "data": data, "total_bas": data[-1] + PAS - 2}


def dessiner(gabarit: Gabarit, textes: dict[tuple[int, int, str], str] | None = None,
             sans_trait: tuple[int, str] | None = None) -> np.ndarray:
    """textes : {(bloc, ligne 1-7, colonne): "7h"} ; sans_trait : (bloc, id_trait) à ne pas dessiner."""
    img = np.full((H, W), 255, np.uint8)
    x = positions(gabarit)
    noir = 0

    def hl(y, xa, xb):
        cv2.line(img, (xa, y), (xb, y), noir, EP)

    def vl(xx, ya, yb):
        cv2.line(img, (xx, ya), (xx, yb), noir, EP)

    # En-tête
    for y, (xa, xb) in [(260, (20, x["signature_d"])), (288, (20, x["signature_d"])),
                        (316, (20, x["aprem_g"]))]:
        hl(y, xa, xb)
    hl(316, x["total_g"], x["signature_d"])
    for b in range(1, gabarit.nb_blocs + 1):
        L = lignes_bloc(b)
        t, st, d, tb = L["titre"], L["sous_titres"], L["data"], L["total_bas"]
        hl(t, x["matin_g"], x["total_g"])
        hl(st, x["date_g"], x["signature_d"])
        for k, y in enumerate(d):
            hl(y, 20, x["total_d"])
            if k in (0, 2, 3, 7):
                hl(y, x["total_d"], x["signature_d"])
        hl(tb, x["aprem_g"], x["total_d"])
        traits = {"date_g": (st, d[-1]), "matin_g": (t, d[-1]), "aprem_g": (t, tb), "total_g": (t, tb),
                  "total_d": (st, tb), "signature_d": (st, d[-1])}
        for tid, (ya, yb) in traits.items():
            if sans_trait != (b, tid):
                vl(x[tid], ya, yb)
        for pid in gabarit.traits_pointilles():
            for y in range(st, d[-1], 8):
                cv2.line(img, (x[pid], y), (x[pid], y + 4), noir, 2)
    for (b, l, col), txt in (textes or {}).items():
        d = lignes_bloc(b)["data"]
        c = next(c for c in gabarit.colonnes if c["id"] == col)
        cv2.putText(img, txt, (x[c["de"]] + 12, d[l] - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.7, 40, 2)
    return img


def tourner(img: np.ndarray, angle: float) -> np.ndarray:
    m = cv2.getRotationMatrix2D((W / 2, H / 2), angle, 1.0)
    return cv2.warpAffine(img, m, (W, H), flags=cv2.INTER_CUBIC, borderValue=255)
