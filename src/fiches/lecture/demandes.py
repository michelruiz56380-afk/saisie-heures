"""Préparation des demandes de lecture A (bloc, avec contexte) et B (cases isolées, mélangées).

Les images préparées ici sont exactement celles qui seront lues, par l'API
ou par un lecteur de test. Le lien numéro -> case de la lecture B est gardé
à part (correspondances_B.json) : le lecteur ne le voit jamais.
"""
from __future__ import annotations

import hashlib
import json
import random
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from fiches.image.decoupage import Zone, image_cadree
from fiches.image.grille import Bloc
from fiches.lecture import prompts

@dataclass
class DemandeA:
    bloc: int
    dossier: Path
    ids: list[str]
    consigne: str


@dataclass
class DemandeB:
    bloc: int
    dossier: Path
    numeros: list[int]
    types: dict[int, str]
    consigne: str


def zones_a_lire(zones: list[Zone]) -> list[Zone]:
    return [z for z in zones if z.lecture == "ia" and z.actif and z.vide is False]


def _ecrire_json(chemin: Path, data) -> None:
    chemin.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def _image_bloc(gris: np.ndarray, bloc: Bloc, debord_gauche: float) -> np.ndarray:
    """Le bloc (titres, 7 lignes, total semaine), avec un bandeau L1..L7 / TS à gauche."""
    x, ys = bloc.x, bloc.y_lignes
    largeur = x["signature_d"] - x["date_g"]
    x0 = int(max(0, x["date_g"] - debord_gauche * largeur))
    x1 = int(x["total_d"] + 6)
    y0 = int(max(0, bloc.y_sous_titres - 4))
    y1 = int(min(gris.shape[0], bloc.y_total_semaine_bas + 0.4 * bloc.hauteur_ligne))
    img = cv2.cvtColor(gris[y0:y1, x0:x1], cv2.COLOR_GRAY2BGR)
    bandeau = np.full((img.shape[0], 70, 3), 255, np.uint8)
    for l in range(1, 8):
        y = int((ys[l - 1] + ys[l]) / 2 - y0) + 8
        cv2.putText(bandeau, f"L{l}", (12, y), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 2, cv2.LINE_AA)
    y = int((ys[-1] + bloc.y_total_semaine_bas) / 2 - y0) + 8
    cv2.putText(bandeau, "TS", (12, y), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 2, cv2.LINE_AA)
    return np.hstack([bandeau, img])


def _planche(tuiles: list[tuple[int, np.ndarray]], colonnes: int = 4) -> np.ndarray:
    """Planche contact pour un lecteur humain ou de test : tuiles agrandies x2, numérotées."""
    tuiles = [(n, cv2.resize(t, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)) for n, t in tuiles]
    w = max(t.shape[1] for _, t in tuiles) + 20
    h = max(t.shape[0] for _, t in tuiles) + 50
    lignes = (len(tuiles) + colonnes - 1) // colonnes
    planche = np.full((lignes * h, colonnes * w, 3), 255, np.uint8)
    for i, (n, t) in enumerate(tuiles):
        r, c = divmod(i, colonnes)
        y, x = r * h, c * w
        cv2.putText(planche, f"n{n}", (x + 8, y + 32), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (200, 0, 0), 2, cv2.LINE_AA)
        planche[y + 42:y + 42 + t.shape[0], x + 8:x + 8 + t.shape[1]] = t
        cv2.rectangle(planche, (x + 2, y + 2), (x + w - 4, y + h - 4), (180, 180, 180), 1)
    return planche


def preparer_demandes(gris: np.ndarray, blocs: list[Bloc], zones: list[Zone], dossier_page: Path,
                      graine: str, debord_gauche: float) -> tuple[list[DemandeA], list[DemandeB]]:
    a_lire = zones_a_lire(zones)
    racine = dossier_page / "lectures"
    demandes_a, demandes_b, correspondances = [], [], {}
    for bloc in blocs:
        zs = [z for z in a_lire if z.bloc == bloc.numero]
        if not zs:
            continue
        # ---- Lecture A : le bloc entier
        dA = racine / "A" / f"b{bloc.numero}"
        dA.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(dA / "image.png"), _image_bloc(gris, bloc, debord_gauche))
        liste = "\n".join(
            f"- {z.id} : ligne {'TS' if z.ligne is None else 'L' + str(z.ligne)}, "
            f"colonne {prompts.LIBELLES_COLONNES[z.type]}" for z in zs)
        consigne_a = prompts.CONSIGNE_A.format(liste=liste)
        _ecrire_json(dA / "demande.json", {"lecture": "A", "bloc": bloc.numero, "images": ["image.png"],
                                            "systeme": prompts.SYSTEME, "consigne": consigne_a,
                                            "ids": [z.id for z in zs], "schema_reponse": prompts.SCHEMA_A})
        demandes_a.append(DemandeA(bloc.numero, dA, [z.id for z in zs], consigne_a))

        # ---- Lecture B : cases isolées, numérotées dans un ordre mélangé (reproductible)
        ordre = list(zs)
        rng = random.Random(int(hashlib.sha256(f"{graine}:{bloc.numero}".encode()).hexdigest()[:12], 16))
        rng.shuffle(ordre)
        dB = racine / "B" / f"b{bloc.numero}"
        dB.mkdir(parents=True, exist_ok=True)
        tuiles, types = [], {}
        for n, z in enumerate(ordre, start=1):
            img = image_cadree(gris, z)
            cv2.imwrite(str(dB / f"{n:02d}.png"), img)
            tuiles.append((n, img))
            types[n] = prompts.TYPES_B[z.type]
            correspondances[f"b{bloc.numero}:{n}"] = z.id
        cv2.imwrite(str(dB / "planche.png"), _planche(tuiles))
        liste_b = "\n".join(f"- n{n} : {t}" for n, t in types.items())
        consigne_b = prompts.CONSIGNE_B.format(n=len(ordre), liste=liste_b)
        _ecrire_json(dB / "demande.json", {"lecture": "B", "bloc": bloc.numero,
                                            "images": [f"{n:02d}.png" for n in types], "planche": "planche.png",
                                            "systeme": prompts.SYSTEME, "consigne": consigne_b,
                                            "numeros": list(types), "schema_reponse": prompts.SCHEMA_B})
        demandes_b.append(DemandeB(bloc.numero, dB, list(types), types, consigne_b))
    racine.mkdir(parents=True, exist_ok=True)
    _ecrire_json(racine / "correspondances_B.json", correspondances)
    return demandes_a, demandes_b
