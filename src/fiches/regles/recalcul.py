"""Recalcul en direct des totaux (jour, semaine, mois) d'après les valeurs COURANTES des champs.

Valeur courante d'un champ :
  - décision « valider » ou « modifier » : la valeur finale retenue par l'opérateur ;
  - décision « refuser » : inconnue (le champ part chez le superviseur) ;
  - pas de décision : la valeur proposée par la lecture (None si illisible ou invalide).

Une valeur inconnue rend la journée « non calculable » : on n'affiche jamais un total
qui reposerait sur une valeur devinée.
"""
from __future__ import annotations

from fiches.regles.controles import HORAIRES, PLAGES
from fiches.regles.normalisation import VIDE, Valeur, minutes_en_texte, normaliser

INCONNUE = Valeur("illisible", None, None, "valeur inconnue")


def valeur_de_texte(type_case: str, texte: str | None) -> Valeur:
    """Reconvertit une valeur normalisée (« 08:00 », « 6:30 », « Repos », « Vide », « 12 ») en Valeur."""
    if texte is None:
        return INCONNUE
    if texte == VIDE:
        return Valeur("vide", VIDE)
    v = normaliser(type_case, texte)
    return v if v.exploitable else INCONNUE


def _ligne(v: dict[str, Valeur]) -> tuple[int | None, str | None]:
    """(durée en minutes, problème) ; durée None si la ligne n'est pas calculable."""
    horaires = {t: v[t] for t in HORAIRES if t in v}
    if any(x.etat == "illisible" for x in horaires.values()):
        return None, "valeur inconnue sur la ligne"
    etats = {x.etat for x in horaires.values()}
    if "repos" in etats and "ok" in etats:
        return None, "« Repos » et des horaires sur la même ligne"
    total = 0
    for deb, fin in PLAGES:
        vd, vf = v.get(deb), v.get(fin)
        if vd is None or vf is None:
            continue
        if vd.etat == "ok" and vf.etat == "ok":
            if vf.minutes <= vd.minutes:
                return None, "heure de fin antérieure ou égale au début"
            total += vf.minutes - vd.minutes
        elif (vd.etat == "ok") != (vf.etat == "ok"):
            return None, "plage horaire incomplète"
    vmf, vad = v.get("matin_fin"), v.get("aprem_debut")
    if vmf and vad and vmf.etat == "ok" and vad.etat == "ok" and vad.minutes < vmf.minutes:
        return None, "l'après-midi commence avant la fin du matin"
    return total, None


def recalculer(champs: list[dict]) -> dict:
    """champs : dicts {type, bloc, ligne, date, valeur_courante (texte normalisé ou None)}."""
    lignes: dict[tuple[int, int], dict] = {}
    totaux_semaine: dict[int, dict] = {}
    for c in champs:
        val = valeur_de_texte(c["type"], c["valeur_courante"])
        if c["ligne"] is not None:
            lg = lignes.setdefault((c["bloc"], c["ligne"]), {"date": None, "v": {}})
            lg["v"][c["type"]] = val
            if c.get("date"):
                lg["date"] = c["date"]
        elif c["type"] == "total_semaine":
            totaux_semaine[c["bloc"]] = {"valeur": val, "connu": c["valeur_courante"] is not None}

    res_lignes = []
    for (bloc, l), lg in sorted(lignes.items()):
        duree, probleme = _ligne(lg["v"])
        tj = lg["v"].get("total_jour")
        ecrit = tj.minutes if tj is not None and tj.etat in ("ok", "repos") else None
        if tj is not None and tj.etat == "illisible":
            c2 = "inconnu"
        elif ecrit is None or duree is None:
            c2 = "non_evaluable"
        else:
            c2 = "ok" if ecrit == duree else "echec"
        res_lignes.append({"bloc": bloc, "ligne": l, "date": lg["date"], "duree_minutes": duree,
                           "total_ecrit_minutes": ecrit, "c2": c2, "probleme": probleme})

    semaines = []
    blocs = sorted({lr["bloc"] for lr in res_lignes} | set(totaux_semaine))
    for b in blocs:
        lrs = [lr for lr in res_lignes if lr["bloc"] == b]
        manquants = sum(1 for lr in lrs if lr["duree_minutes"] is None)
        calc = None if manquants else sum(lr["duree_minutes"] for lr in lrs)
        ts = totaux_semaine.get(b)
        ecrit = ts["valeur"].minutes if ts and ts["valeur"].etat in ("ok", "repos") else None
        if ts is None or ecrit is None or calc is None:
            c3 = "non_evaluable"
        else:
            c3 = "ok" if ecrit == calc else "echec"
        semaines.append({"bloc": b, "duree_calculee_minutes": calc, "total_ecrit_minutes": ecrit, "c3": c3,
                         "jours_non_calculables": manquants,
                         "duree_calculee": minutes_en_texte(calc), "total_ecrit": minutes_en_texte(ecrit)})

    manquants = sum(1 for lr in res_lignes if lr["duree_minutes"] is None)
    mois = None if manquants else sum(lr["duree_minutes"] for lr in res_lignes)
    return {"lignes": res_lignes, "semaines": semaines, "mois_minutes": mois, "mois": minutes_en_texte(mois),
            "jours_non_calculables": manquants}
