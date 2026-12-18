"""Image de contrôle : chaque case détectée encadrée et numérotée,
pour une vérification visuelle humaine."""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from fiches.image.decoupage import Zone
from fiches.image.grille import ResultatGrille

ECHELLE = 1.5
# Couleurs BGR
BLEU, VERT, GRIS, VIOLET, ORANGE, ROUGE = (200, 90, 0), (60, 160, 60), (170, 170, 170), (160, 40, 160), (0, 140, 255), (0, 0, 220)
POLICE = cv2.FONT_HERSHEY_SIMPLEX
JOURS_COURTS = ["lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim."]


def _rect(img, r, couleur, ep=2):
    x0, y0, x1, y1 = (int(round(v * ECHELLE)) for v in r)
    cv2.rectangle(img, (x0 + 1, y0 + 1), (x1 - 1, y1 - 1), couleur, ep)
    return x0, y0, x1, y1


def _texte(img, txt, x, y, couleur, taille=0.45, ep=1):
    cv2.putText(img, txt, (x, y), POLICE, taille, (255, 255, 255), ep + 3, cv2.LINE_AA)
    cv2.putText(img, txt, (x, y), POLICE, taille, couleur, ep, cv2.LINE_AA)


def dessiner(gris: np.ndarray, grille: ResultatGrille, zones: list[Zone], chemin: Path, titre: str) -> None:
    img = cv2.cvtColor(gris, cv2.COLOR_GRAY2BGR)
    img = cv2.resize(img, None, fx=ECHELLE, fy=ECHELLE, interpolation=cv2.INTER_CUBIC)
    numero_colonne = {"date": "1", "matin_debut": "2", "matin_fin": "3", "aprem_debut": "4",
                      "aprem_fin": "5", "total_jour": "6", "total_semaine": "T",
                      "signature_salarie": "S1", "signature_employeur": "S2"}
    for z in zones:
        if z.type in numero_colonne:
            if z.type.startswith("signature"):
                couleur = {"presente": ORANGE, "absente": ROUGE}.get(z.signature or "", VIOLET)
            elif not z.actif:
                couleur = GRIS
            elif z.type == "total_semaine":
                couleur = VIOLET
            else:
                couleur = VERT if z.vide else BLEU
            x0, y0, x1, y1 = _rect(img, z.rect, couleur)
            _texte(img, numero_colonne[z.type], x0 + 4, y0 + 15, couleur, 0.42)
            if z.type.startswith("signature"):
                _texte(img, f"{numero_colonne[z.type]} {z.signature}", x0 + 30, y0 + 15, couleur, 0.42)
        else:  # en-tête
            x0, y0, x1, y1 = _rect(img, z.rect, ROUGE)
            _texte(img, z.id, x0 + 6, y1 - 6, ROUGE, 0.5)
    # Étiquette de chaque ligne, à droite du panneau signatures.
    for b in grille.blocs:
        xd = int(b.x["signature_d"] * ECHELLE) + 10
        for l in range(1, 8):
            z = next((z for z in zones if z.bloc == b.numero and z.ligne == l and z.type == "date"), None)
            y = int((b.y_lignes[l - 1] + b.y_lignes[l]) / 2 * ECHELLE) + 5
            etiquette = f"b{b.numero}l{l}"
            if z is not None and z.date:
                jj, mm = z.date[8:10], z.date[5:7]
                etiquette += f" {JOURS_COURTS[l - 1]} {jj}/{mm}"
            else:
                etiquette += " (hors mois)"
            _texte(img, etiquette, xd, y, BLEU if z is not None and z.actif else GRIS, 0.5)
        for pid, ok in b.pointilles_mesures.items():
            x = int(b.x[pid] * ECHELLE)
            cv2.line(img, (x, int(b.y_lignes[0] * ECHELLE)), (x, int(b.y_lignes[-1] * ECHELLE)),
                     VERT if ok else ROUGE, 1)
    # Bandeau
    bandeau = np.full((150, img.shape[1], 3), 255, np.uint8)
    _texte(bandeau, titre, 15, 30, (0, 0, 0), 0.7, 2)
    etat = "GRILLE RECONNUE" if grille.complete else "GRILLE NON RECONNUE : " + " ; ".join(grille.echecs)
    _texte(bandeau, etat, 15, 62, VERT if grille.complete else ROUGE, 0.6, 2)
    _texte(bandeau, "Colonnes : 1 Date  2 Matin debut  3 Matin fin  4 AM debut  5 AM fin  6 Total jour  "
                    "T Total semaine  S1/S2 Signatures salarie/employeur", 15, 94, (0, 0, 0), 0.5)
    x = 15
    for txt, c in [("bleu : encre -> lecture IA", BLEU), ("vert : vide (sans IA)", VERT),
                   ("gris : hors du mois", GRIS), ("violet : total semaine", VIOLET),
                   ("orange/rouge : signature presente/absente", ORANGE)]:
        _texte(bandeau, txt, x, 126, c, 0.5)
        x += 18 + cv2.getTextSize(txt, POLICE, 0.5, 1)[0][0]
    chemin.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(chemin), np.vstack([bandeau, img]))
