"""Mesure de l'encre manuscrite dans une zone, traits imprimés retirés.
Sert à : détecter les cases vides (sans appel à l'IA), les débordements,
et la présence d'une signature."""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from fiches.image.preparation import binariser, masque_traits


@dataclass
class MesureEncre:
    pixels: int            # pixels d'encre (composantes significatives seulement)
    part: float            # pixels / surface de la zone intérieure
    touche_bord: bool      # de l'encre atteint le bord intérieur de la case (débordement probable)


class Encreur:
    """Prépare une fois par page l'image d'encre « sans les traits »."""

    def __init__(self, gris: np.ndarray, min_composante_px: int):
        b = binariser(gris)
        traits = masque_traits(b, 25, horizontal=True) | masque_traits(b, 25, horizontal=False)
        traits = cv2.dilate(traits, np.ones((3, 3), np.uint8))
        self.encre = cv2.bitwise_and(b, cv2.bitwise_not(traits))
        self.min_px = min_composante_px

    def mesurer(self, x0: float, y0: float, x1: float, y1: float, retrait: int = 4) -> MesureEncre:
        xa, ya, xb, yb = int(x0) + retrait, int(y0) + retrait, int(x1) - retrait, int(y1) - retrait
        zone = self.encre[max(0, ya):max(0, yb), max(0, xa):max(0, xb)]
        if zone.size == 0:
            return MesureEncre(0, 0.0, False)
        n, lab, stats, _ = cv2.connectedComponentsWithStats(zone, connectivity=8)
        garde = np.zeros(n, bool)
        garde[1:] = stats[1:, cv2.CC_STAT_AREA] >= self.min_px
        utile = garde[lab]
        px = int(utile.sum())
        bord = bool(utile[0, :].any() or utile[-1, :].any() or utile[:, 0].any() or utile[:, -1].any())
        return MesureEncre(px, px / zone.size, bord)

    def deborde(self, x0: float, y0: float, x1: float, y1: float,
                tol_v: float = 0.25, tol_h: float = 0.10) -> bool:
        """L'écriture qui commence dans la case en sort-elle nettement (au-delà de
        tol_v x hauteur ou tol_h x largeur) ? Sert au critère « respect des cases »."""
        h, w = y1 - y0, x1 - x0
        X0, Y0 = int(max(0, x0 - w)), int(max(0, y0 - 2 * h))
        X1, Y1 = int(min(self.encre.shape[1], x1 + w)), int(min(self.encre.shape[0], y1 + 2 * h))
        zone = self.encre[Y0:Y1, X0:X1]
        n, lab, stats, _ = cv2.connectedComponentsWithStats(zone, connectivity=8)
        ix0, iy0, ix1, iy1 = int(x0) - X0 + 4, int(y0) - Y0 + 4, int(x1) - X0 - 4, int(y1) - Y0 - 4
        for i in range(1, n):
            x, y, ww, hh, aire = stats[i]
            if aire < self.min_px:
                continue
            if x + ww <= ix0 or x >= ix1 or y + hh <= iy0 or y >= iy1:
                continue  # composante hors de la case
            if not (lab[iy0:iy1, ix0:ix1] == i).any():
                continue
            if (y < iy0 - tol_v * h or y + hh > iy1 + tol_v * h or
                    x < ix0 - tol_h * w or x + ww > ix1 + tol_h * w):
                return True
        return False
