"""Normalisation des valeurs lues (texte brut -> valeur exploitable).

Règle d'or : aucune interprétation hasardeuse. Ce qui ne correspond à aucun
format connu est « invalide » et remonte en rouge, jamais corrigé en silence.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

REPOS, VIDE = "Repos", "Vide"


@dataclass(frozen=True)
class Valeur:
    etat: str                 # ok | vide | repos | invalide | illisible
    texte: str | None = None  # forme normalisée : "07:00", "6:30", "Repos", "Vide", "12"
    minutes: int | None = None  # heure -> minutes depuis minuit ; durée -> minutes ; date -> jour
    motif: str | None = None

    @property
    def exploitable(self) -> bool:
        return self.etat in ("ok", "vide", "repos")


ILLISIBLE = Valeur("illisible", None, None, "lecture impossible")
_TIRETS = {"-", "–", "—", "_", "/", "x", "X"}


def _nettoyer(brut: str) -> str:
    s = unicodedata.normalize("NFKC", brut).strip()
    s = re.sub(r"\s+", "", s)
    return s


def _est_repos(s: str) -> bool:
    # « Repos », « repos », « R », « Rep », « repo » (abrégé ou débordant sur deux cases)
    return bool(re.fullmatch(r"r(e(p(o(s)?)?)?)?\.?", s.lower()))


def _vide(brut: str | None) -> bool:
    return brut is None or _nettoyer(brut) == "" or _nettoyer(brut) in _TIRETS


def normaliser_heure(brut: str | None) -> Valeur:
    """5h, 5h00, 5:00, 05h -> 05:00 ; 13h30, 13.30, 13:30 -> 13:30 ; Repos/R -> Repos ; vide/tiret -> Vide."""
    if _vide(brut):
        return Valeur("vide", VIDE)
    s = _nettoyer(brut)
    if _est_repos(s):
        return Valeur("repos", REPOS)
    m = re.fullmatch(r"(\d{1,2})(?:[hH:.](\d{2})?|[hH])", s) or re.fullmatch(r"(\d{1,2})", s)
    if not m:
        return Valeur("invalide", None, None, f"format d'heure non reconnu : « {brut} »")
    h = int(m.group(1))
    mn = int(m.group(2)) if m.lastindex and m.lastindex >= 2 and m.group(2) else 0
    if s.isdigit() and len(s) > 2:
        return Valeur("invalide", None, None, f"format d'heure non reconnu : « {brut} »")
    if h > 23 or mn > 59:
        return Valeur("invalide", None, None, f"heure impossible : « {brut} »")
    return Valeur("ok", f"{h:02d}:{mn:02d}", h * 60 + mn)


def normaliser_duree(brut: str | None) -> Valeur:
    """6h30 -> 6:30 (390 min) ; 4h -> 4:00 ; 6,5 -> 6:30 ; 6.30 / 6:30 -> 6:30 ; Repos -> Repos (0)."""
    if _vide(brut):
        return Valeur("vide", VIDE)
    s = _nettoyer(brut)
    if _est_repos(s):
        return Valeur("repos", REPOS, 0)
    m = re.fullmatch(r"(\d{1,3})(?:[hH](\d{2})?|[:.](\d{2}))", s)
    if m:
        h, mn = int(m.group(1)), int(m.group(2) or m.group(3) or 0)
        if mn > 59:
            return Valeur("invalide", None, None, f"durée impossible : « {brut} »")
        return _duree(h * 60 + mn)
    m = re.fullmatch(r"(\d{1,3})(?:,(\d{1,2}))?", s)   # 6 ; 6,5 ; 6,25 (heures décimales)
    if m:
        dec = m.group(2)
        frac = int(dec) / (10 ** len(dec)) if dec else 0
        minutes = int(m.group(1)) * 60 + frac * 60
        if abs(minutes - round(minutes)) > 1e-6:
            return Valeur("invalide", None, None, f"durée non convertible en minutes : « {brut} »")
        return _duree(int(round(minutes)))
    return Valeur("invalide", None, None, f"format de durée non reconnu : « {brut} »")


def _duree(minutes: int) -> Valeur:
    return Valeur("ok", f"{minutes // 60}:{minutes % 60:02d}", minutes)


def normaliser_date(brut: str | None) -> Valeur:
    """'12' -> jour 12 ; '12/07' ou '12/07/2026' -> jour 12. Le mois écrit n'est pas vérifié ici."""
    if _vide(brut):
        return Valeur("vide", VIDE)
    s = _nettoyer(brut)
    m = re.fullmatch(r"(\d{1,2})(?:[/.\-]\d{1,2}(?:[/.\-]\d{2,4})?)?", s)
    if not m:
        return Valeur("invalide", None, None, f"date non reconnue : « {brut} »")
    j = int(m.group(1))
    if not 1 <= j <= 31:
        return Valeur("invalide", None, None, f"jour impossible : « {brut} »")
    return Valeur("ok", str(j), j)


def normaliser(type_case: str, brut: str | None, lisible: bool = True) -> Valeur:
    if not lisible:
        return ILLISIBLE
    if type_case == "date":
        return normaliser_date(brut)
    if type_case in ("total_jour", "total_semaine"):
        return normaliser_duree(brut)
    return normaliser_heure(brut)


def fragment_de_repos(brut: str | None) -> bool:
    """« s », « os », « pos »... : morceau de « Repos » qui déborde dans la case voisine."""
    if brut is None:
        return False
    s = _nettoyer(brut).lower()
    return 0 < len(s) <= 4 and s.isalpha() and "repos".endswith(s)


def minutes_en_texte(minutes: int | None) -> str | None:
    if minutes is None:
        return None
    return f"{minutes // 60}:{minutes % 60:02d}"
