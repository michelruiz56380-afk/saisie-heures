"""Correspondance (bloc, ligne) -> date, selon l'ancrage du gabarit."""
from __future__ import annotations

import calendar
from datetime import date, timedelta

JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet",
        "août", "septembre", "octobre", "novembre", "décembre"]


def lire_mois(texte: str) -> tuple[int, int]:
    """'2026-07' -> (2026, 7). Lève ValueError si le format est invalide."""
    try:
        annee, mois = (int(p) for p in texte.split("-"))
    except ValueError as e:
        raise ValueError(f"Mois invalide : {texte!r} (format attendu AAAA-MM)") from e
    if not 1 <= mois <= 12 or not 1900 <= annee <= 2100:
        raise ValueError(f"Mois invalide : {texte!r}")
    return annee, mois


def date_de_ligne(annee: int, mois: int, bloc: int, ligne: int, ancrage: str = "semaine_civile") -> date | None:
    """Date attendue pour la ligne `ligne` (1-7) du bloc `bloc` (1-6).
    None si la ligne tombe hors du mois (ligne inactive)."""
    premier = date(annee, mois, 1)
    if ancrage == "semaine_civile":
        debut = premier - timedelta(days=premier.weekday())   # lundi de la 1re semaine
    elif ancrage == "premier_du_mois":
        debut = premier
    else:
        raise ValueError(f"Ancrage inconnu : {ancrage}")
    d = debut + timedelta(days=7 * (bloc - 1) + (ligne - 1))
    return d if d.month == mois and d.year == annee else None


def libelle_date(d: date) -> str:
    """date(2026, 7, 2) -> 'jeudi 2 juillet 2026'."""
    return f"{JOURS[d.weekday()]} {d.day} {MOIS[d.month - 1]} {d.year}"


def nb_jours(annee: int, mois: int) -> int:
    return calendar.monthrange(annee, mois)[1]
