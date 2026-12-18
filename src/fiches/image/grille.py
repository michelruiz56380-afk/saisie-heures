"""Détection de la grille, bloc par bloc, et comparaison au gabarit.

Principe : on ne « devine » jamais une case. Si les traits trouvés ne
correspondent pas au gabarit (nombre, position, régularité), le bloc est
déclaré non reconnu et ne sera pas lu.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from itertools import combinations

import cv2
import numpy as np

from fiches.gabarit import Gabarit
from fiches.image.preparation import binariser, masque_traits


@dataclass
class Bloc:
    numero: int                       # 1 à 6
    x: dict[str, float]               # id du trait vertical -> abscisse (px)
    y_titre_groupe: float             # haut de « Matin / Après midi »
    y_sous_titres: float              # haut de « Date / H. début / ... »
    y_lignes: list[float]             # 8 traits : haut ligne 1 ... bas ligne 7
    y_total_semaine_bas: float
    pointilles_mesures: dict[str, bool] = field(default_factory=dict)
    avertissements: list[str] = field(default_factory=list)

    @property
    def hauteur_ligne(self) -> float:
        return float(np.mean(np.diff(self.y_lignes)))


@dataclass
class Entete:
    y_traits: list[float]             # 3 traits : haut titre, bas titre, bas Société/Salarié
    x_gauche: float                   # bord gauche visible (0 si coupé)


@dataclass
class ResultatGrille:
    blocs: list[Bloc]
    echecs: list[str]                 # motifs en clair
    entete: Entete | None
    nb_blocs_attendus: int

    @property
    def complete(self) -> bool:
        return not self.echecs and len(self.blocs) == self.nb_blocs_attendus


# ---------------------------------------------------------------- outils

def _groupes(indices: np.ndarray, ecart_max: int = 2) -> list[tuple[int, int]]:
    """Regroupe des indices consécutifs : [3,4,5,9,10] -> [(3,5),(9,10)]."""
    if len(indices) == 0:
        return []
    groupes, debut, prec = [], int(indices[0]), int(indices[0])
    for i in indices[1:]:
        i = int(i)
        if i - prec > ecart_max:
            groupes.append((debut, prec))
            debut = i
        prec = i
    groupes.append((debut, prec))
    return groupes


def _traits_horizontaux(mask_h: np.ndarray, x0: int, x1: int, y0: int, y1: int,
                        couverture: float = 0.6) -> list[float]:
    """Ordonnées des traits horizontaux couvrant au moins `couverture` de [x0, x1]."""
    y0, y1 = max(0, y0), min(mask_h.shape[0], y1)
    zone = mask_h[y0:y1, x0:x1]
    if zone.size == 0:
        return []
    profil = zone.sum(1) / 255.0 / max(1, x1 - x0)
    return [y0 + (a + b) / 2 for a, b in _groupes(np.where(profil >= couverture)[0])]


def fenetres_regulieres(ys: list[float], n: int, tolerance: float) -> list[list[float]]:
    """Toutes les suites de `n` traits consécutifs à espacement régulier.
    Les traits voisins (bas de l'en-tête, haut du bloc suivant) sont ainsi écartés
    sans seuil arbitraire ; un trait parasite au milieu fait échouer le bloc."""
    res = []
    for i in range(len(ys) - n + 1):
        f = ys[i:i + n]
        pas = np.diff(f)
        if np.all(np.abs(pas - np.median(pas)) <= tolerance * np.median(pas)):
            res.append(list(f))
    return res


# ---------------------------------------------------------------- verticales

@dataclass
class _Verticale:
    x: float
    y0: int
    y1: int


def _longues_verticales(mask_v: np.ndarray, hauteur_min: int) -> list[_Verticale]:
    n, _, stats, _ = cv2.connectedComponentsWithStats(mask_v, connectivity=8)
    res = []
    for i in range(1, n):
        x, y, w, h, _ = stats[i]
        if h >= hauteur_min and w <= 30:
            res.append(_Verticale(x + w / 2, int(y), int(y + h)))
    return res


def _grouper_par_bloc(verts: list[_Verticale], ecart: float) -> list[list[_Verticale]]:
    verts = sorted(verts, key=lambda v: (v.y0 + v.y1) / 2)
    groupes: list[list[_Verticale]] = []
    for v in verts:
        c = (v.y0 + v.y1) / 2
        if groupes and abs(c - np.mean([(g.y0 + g.y1) / 2 for g in groupes[-1]])) <= ecart:
            groupes[-1].append(v)
        else:
            groupes.append([v])
    return groupes


def apparier_verticales(xs: list[float], modele: dict[str, float], tolerance: float) -> dict[str, float] | None:
    """Associe des abscisses mesurées aux traits pleins du gabarit.

    On essaie chaque couple (premier trait, dernier trait) parmi les mesures,
    on en déduit l'échelle, puis on vérifie que CHAQUE trait plein du gabarit
    a une mesure à moins de `tolerance` x largeur. Aucune approximation :
    s'il manque un trait, on renvoie None.
    """
    ids = sorted(modele, key=modele.get)
    r_min, r_max = modele[ids[0]], modele[ids[-1]]
    meilleur, meilleure_err = None, float("inf")
    for a, b in combinations(sorted(xs), 2):
        largeur = (b - a) / (r_max - r_min)
        if largeur < 200:
            continue
        tol = tolerance * largeur
        res, err = {}, 0.0
        for i in ids:
            attendu = a + (modele[i] - r_min) * largeur
            proche = min(xs, key=lambda x: abs(x - attendu))
            if abs(proche - attendu) > tol:
                break
            res[i] = proche
            err += abs(proche - attendu)
        else:
            if len(set(res.values())) == len(ids) and err < meilleure_err:
                meilleur, meilleure_err = res, err
    return meilleur


# ---------------------------------------------------------------- pointillés

def _mesurer_pointille(binaire: np.ndarray, x_g: float, x_d: float, attendu: float,
                       y0: float, y1: float) -> float | None:
    """Cherche le trait en pointillés près de `attendu`, entre deux traits pleins.
    Un pointillé = une colonne de pixels encrée sur une bonne part de la hauteur,
    par petits segments réguliers. Renvoie None s'il n'est pas trouvé."""
    largeur = x_d - x_g
    xa, xb = int(attendu - 0.15 * largeur), int(attendu + 0.15 * largeur)
    zone = binaire[int(y0):int(y1), xa:xb]
    if zone.size == 0:
        return None
    # On retire les traits horizontaux pour ne garder que les segments verticaux.
    zone = cv2.morphologyEx(zone, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, 4)))
    profil = np.convolve(zone.sum(0) / 255.0 / zone.shape[0], np.ones(3) / 3, mode="same")
    i = int(np.argmax(profil))
    if profil[i] < 0.25:
        return None
    return float(xa + i)


# ---------------------------------------------------------------- détection

def detecter_grille(gris: np.ndarray, gabarit: Gabarit) -> ResultatGrille:
    hauteur, largeur = gris.shape
    binaire = binariser(gris)
    mask_v = masque_traits(binaire, max(25, hauteur // 60), horizontal=False)
    mask_v = cv2.morphologyEx(mask_v, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (1, 9)))
    det = gabarit.detection
    nb_attendus = gabarit.nb_blocs

    # 1) Bandes de blocs : on regroupe les verticales propres à un seul bloc
    #    (certaines verticales traversent plusieurs blocs sans interruption).
    verts = _longues_verticales(mask_v, hauteur_min=int(0.06 * hauteur))
    locales = [v for v in verts if (v.y1 - v.y0) <= 0.2 * hauteur]
    groupes = [g for g in _grouper_par_bloc(locales, ecart=0.04 * hauteur) if len(g) >= 2]

    pleins = gabarit.traits_pleins()
    pointilles = gabarit.traits_pointilles()
    blocs: list[Bloc] = []
    echecs: list[str] = []

    for rang, groupe in enumerate(groupes, start=1):
        y_haut = min(v.y0 for v in groupe)
        y_bas = max(v.y1 for v in groupe)
        # 2) Dans la bande, une abscisse est un trait si elle est encrée sur
        #    au moins 60 % de la hauteur de la bande.
        bande = mask_v[y_haut:y_bas, :]
        profil = bande.sum(0) / 255.0 / max(1, y_bas - y_haut)
        xs = [(a + b) / 2 for a, b in _groupes(np.where(profil >= 0.6)[0], ecart_max=3)]
        x = apparier_verticales(xs, pleins, det["tolerance_position_traits"])
        if x is None:
            echecs.append(f"bloc {rang} : traits verticaux non conformes au gabarit ({len(xs)} trouvés)")
            continue
        bloc = _construire_bloc(rang, x, y_haut, y_bas, binaire, gabarit, pointilles)
        if isinstance(bloc, str):
            echecs.append(f"bloc {rang} : {bloc}")
        else:
            blocs.append(bloc)

    if len(blocs) + len(echecs) != nb_attendus:
        echecs.append(f"{len(blocs) + len(echecs)} bloc(s) trouvé(s) sur {nb_attendus} attendus")

    entete = _detecter_entete(binaire, blocs[0]) if blocs and blocs[0].numero == 1 else None
    return ResultatGrille(blocs, echecs, entete, nb_attendus)


def _construire_bloc(numero: int, x: dict[str, float], y_haut: int, y_bas: int,
                     binaire: np.ndarray, gabarit: Gabarit, pointilles: dict[str, float]) -> Bloc | str:
    det = gabarit.detection
    largeur_bloc = x["signature_d"] - x["date_g"]
    mg = 5
    # Traits horizontaux, mesurés dans la colonne Matin (pleine largeur du tableau horaire).
    xa, xb = int(x["matin_g"] + mg), int(x["aprem_g"] - mg)
    mask_h = masque_traits(binaire, max(30, int(0.6 * (xb - xa))), horizontal=True)
    ys = _traits_horizontaux(mask_h, xa, xb, y_haut - 15, y_bas + 15)
    attendu = gabarit.traits_horizontaux_matin
    fenetres = fenetres_regulieres(ys, attendu, det["tolerance_regularite_lignes"])
    if len(fenetres) != 1:
        motif = "aucune" if not fenetres else "plusieurs"
        return (f"{motif} série de {attendu} traits horizontaux réguliers dans la colonne Matin "
                f"({len(ys)} traits trouvés)")
    ys = fenetres[0]
    y_lignes = ys[2:]
    pas = np.diff(y_lignes)

    # Bas de la ligne « Total semaine », mesuré dans la colonne Total journalier.
    xa_t, xb_t = int(x["total_g"] + mg), int(x["total_d"] - mg)
    mask_ht = masque_traits(binaire, max(30, int(0.6 * (xb_t - xa_t))), horizontal=True)
    h_ligne = float(np.mean(pas))
    ys_t = _traits_horizontaux(mask_ht, xa_t, xb_t, int(y_lignes[-1] + 0.5 * h_ligne), int(y_lignes[-1] + 1.6 * h_ligne))
    if len(ys_t) != 1:
        return "trait du bas de « Total semaine » introuvable"

    bloc = Bloc(numero, dict(x), ys[0], ys[1], y_lignes, ys_t[0])

    # Pointillés : mesurés si possible, sinon placés d'après les proportions du gabarit
    # (géométrie d'un formulaire imprimé, pas une valeur lue) et signalés.
    for pid, r in pointilles.items():
        g, d = gabarit.voisins_pleins(pid)
        attendu_x = x[g] + (r - gabarit.x_rel(g)) / (gabarit.x_rel(d) - gabarit.x_rel(g)) * (x[d] - x[g])
        mesure = _mesurer_pointille(binaire, x[g], x[d], attendu_x, y_lignes[0], y_lignes[-1])
        if mesure is not None and abs(mesure - attendu_x) <= det["tolerance_position_traits"] * largeur_bloc:
            bloc.x[pid] = mesure
            bloc.pointilles_mesures[pid] = True
        else:
            bloc.x[pid] = attendu_x
            bloc.pointilles_mesures[pid] = False
            bloc.avertissements.append(f"pointillé {pid} non détecté : placé d'après les proportions du gabarit")
    return bloc


def _detecter_entete(binaire: np.ndarray, bloc1: Bloc) -> Entete | None:
    x0, x1 = 0, int(bloc1.x["signature_d"])
    h = bloc1.hauteur_ligne
    mask_h = masque_traits(binaire, max(40, int(0.3 * (x1 - x0))), horizontal=True)
    ys = _traits_horizontaux(mask_h, x0, x1, int(bloc1.y_titre_groupe - 5 * h), int(bloc1.y_titre_groupe - 5),
                             couverture=0.3)
    if len(ys) < 3:
        return None
    ys = ys[-3:]
    return Entete(ys, 0.0)
