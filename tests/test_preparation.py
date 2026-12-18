import cv2
import numpy as np

import formulaire_synthetique as fs
from fiches.image.grille import detecter_grille
from fiches.image.preparation import preparer


def test_photo_en_perspective_remise_a_plat(gabarit):
    """Photo simulée : la fiche (papier blanc) posée de travers sur un fond sombre."""
    fiche = fs.dessiner(gabarit)
    fond = np.full((2800, 2200), 60, np.uint8)
    src = np.float32([[0, 0], [fs.W, 0], [fs.W, fs.H], [0, fs.H]])
    dst = np.float32([[230, 160], [1950, 230], [2010, 2640], [170, 2560]])
    m = cv2.getPerspectiveTransform(src, dst)
    photo = cv2.warpPerspective(fiche, m, (2200, 2800), dst=fond.copy(), borderMode=cv2.BORDER_TRANSPARENT)
    redresse, infos = preparer(photo, est_photo=True)
    assert infos["perspective_corrigee"]
    g = detecter_grille(redresse, gabarit)
    assert g.complete, g.echecs
