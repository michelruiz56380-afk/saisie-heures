"""Normalisation des deux lectures, contrôles C1 à C8 et statut de chaque champ.

Un champ n'est VERT que si : les deux lectures donnent la même valeur normalisée,
la valeur est valide, et aucun contrôle de sa ligne n'échoue. Tout le reste
passe devant un humain (orange) ou doit être corrigé (rouge).
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from fiches.regles.normalisation import (REPOS, VIDE, Valeur, fragment_de_repos, minutes_en_texte,
                                         normaliser)

HORAIRES = ("matin_debut", "matin_fin", "aprem_debut", "aprem_fin")
PLAGES = (("matin_debut", "matin_fin"), ("aprem_debut", "aprem_fin"))
ROUGES = {"C4", "C5", "L0"}   # L0 = lecture impossible

MOTIFS = {
    "L0": "lecture impossible",
    "C1": "deux lectures différentes",
    "C2": "total du jour incohérent",
    "C3": "total de la semaine incohérent",
    "C4": "date incohérente avec le calendrier",
    "C5": "valeur invalide",
    "C6": "amplitude de la journée trop longue",
    "C7": "valeur inhabituelle pour ce salarié",
    "C8": "salarié absent du référentiel",
}


@dataclass
class LectureNorm:
    brut: str | None
    alternative: str | None
    lisible: bool
    valeur: Valeur


@dataclass
class Champ:
    id: str
    type: str
    bloc: int
    ligne: int | None
    date: str | None
    source: str                       # "ia" | "vide_sans_ia"
    a: LectureNorm | None = None
    b: LectureNorm | None = None
    valeur: Valeur | None = None      # valeur proposée (lecture A, normalisée)
    alternative: str | None = None
    motifs: list[dict] = field(default_factory=list)
    alternatives_ecartees: list[dict] = field(default_factory=list)
    capture: str | None = None
    capture_ligne: str | None = None

    def signaler(self, code: str, detail: str | None = None) -> None:
        if any(m["code"] == code and m.get("detail") == detail for m in self.motifs):
            return
        self.motifs.append({"code": code, "texte": MOTIFS[code], "detail": detail})

    @property
    def statut(self) -> str:
        codes = {m["code"] for m in self.motifs}
        if codes & ROUGES:
            return "rouge"
        return "orange" if codes else "vert"


def _norm(type_case: str, lecture) -> LectureNorm:
    v = normaliser(type_case, lecture.brut, lecture.lisible)
    return LectureNorm(lecture.brut, lecture.alternative, lecture.lisible, v)


def _repos_sur_la_ligne(champs_ligne: dict[str, Champ]) -> None:
    """« Repos » (même écrit à cheval sur deux cases) vaut pour toute la ligne : dès qu'une des deux
    lectures lit « Repos » dans une case horaire, les autres cases horaires vides, ou ne contenant
    qu'un morceau de « Repos », deviennent Repos DANS LES DEUX LECTURES. La case « Repos » elle-même
    reste comparée normalement (C1 / L0) : l'extension ne masque aucun désaccord sur le mot lu."""
    horaires = [c for t, c in champs_ligne.items() if t in HORAIRES]
    if not any(l.valeur.etat == "repos" for c in horaires for l in (c.a, c.b)):
        return
    for c in horaires:
        for l in (c.a, c.b):
            if l.valeur.etat == "vide" or (l.valeur.etat == "invalide" and fragment_de_repos(l.brut)):
                l.valeur = Valeur("repos", REPOS, None, "Repos étendu à toute la ligne")


@dataclass
class ResultatControles:
    champs: list[Champ]
    lignes: list[dict]
    semaines: list[dict]
    total_mois_minutes: int | None
    controles: list[dict]             # un enregistrement par contrôle évalué
    entete: dict


def analyser(zones, lectures_a: dict, lectures_b: dict, config: dict, salarie: str | None,
             referentiel: set[str] | None) -> ResultatControles:
    """zones : zones découpées ; lectures_a / lectures_b : id -> Lecture (cases lues par l'IA)."""
    cfg = config["controles"]
    champs: dict[str, Champ] = {}
    for z in zones:
        if z.lecture != "ia" or not z.actif or z.bloc is None:
            continue
        c = Champ(z.id, z.type, z.bloc, z.ligne, z.date, "vide_sans_ia" if z.vide else "ia",
                  capture=z.capture, capture_ligne=z.capture_ligne)
        if z.vide:
            vide = LectureNorm("", None, True, Valeur("vide", VIDE))
            c.a, c.b = vide, LectureNorm("", None, True, Valeur("vide", VIDE))
        else:
            c.a, c.b = _norm(z.type, lectures_a[z.id]), _norm(z.type, lectures_b[z.id])
        champs[z.id] = c

    # Lignes de jours
    par_ligne: dict[tuple[int, int], dict[str, Champ]] = {}
    for c in champs.values():
        if c.ligne is not None:
            par_ligne.setdefault((c.bloc, c.ligne), {})[c.type] = c
    for ligne in par_ligne.values():
        _repos_sur_la_ligne(ligne)

    # Valeur proposée, alternative, L0 / C1 / C5 (format)
    for c in champs.values():
        c.valeur = c.a.valeur
        if c.a.valeur.etat == "illisible" or c.b.valeur.etat == "illisible":
            c.signaler("L0", "au moins une des deux lectures n'a pas pu lire la case")
        if c.a.valeur.texte != c.b.valeur.texte and "illisible" not in (c.a.valeur.etat, c.b.valeur.etat):
            c.signaler("C1", f"lecture A « {c.a.brut} », lecture B « {c.b.brut} »")
            c.alternative = c.b.valeur.texte or c.b.brut
        elif c.a.alternative:
            alt = normaliser(c.type, c.a.alternative)
            c.alternative = alt.texte or c.a.alternative
        if c.valeur.etat == "invalide":
            c.signaler("C5", c.valeur.motif)

    controles: list[dict] = []
    lignes_res: list[dict] = []
    for (bloc, l), ligne in sorted(par_ligne.items()):
        lignes_res.append(_controler_ligne(bloc, l, ligne, cfg, controles))

    # C7 : valeurs inhabituelles (par type d'horaire, sur le mois)
    for t in HORAIRES:
        vals = [c for c in champs.values() if c.type == t and c.valeur and c.valeur.etat == "ok"]
        if not vals:
            continue
        habituel, n = Counter(c.valeur.minutes for c in vals).most_common(1)[0]
        if n < cfg["c7_occurrences_min"]:
            continue
        for c in vals:
            if abs(c.valeur.minutes - habituel) > cfg["c7_ecart_minutes"]:
                c.signaler("C7", f"habituellement {minutes_en_texte(habituel).zfill(5)}")
                controles.append({"code": "C7", "portee": "champ", "objet": c.id, "resultat": "echec"})

    # C3 : semaines
    semaines = []
    lignes_par_bloc: dict[int, list[dict]] = {}
    for lr in lignes_res:
        lignes_par_bloc.setdefault(lr["bloc"], []).append(lr)
    for bloc, lrs in sorted(lignes_par_bloc.items()):
        ts = champs.get(f"b{bloc}.total_semaine")
        calc = None if any(lr["duree_minutes"] is None for lr in lrs) else sum(lr["duree_minutes"] for lr in lrs)
        ecrit = ts.valeur.minutes if ts and ts.valeur and ts.valeur.etat in ("ok", "repos") else None
        res = {"bloc": bloc, "duree_calculee_minutes": calc, "total_ecrit_minutes": ecrit, "c3": "non_evaluable"}
        if ts is not None and ecrit is not None and calc is not None:
            ok = ecrit == calc
            res["c3"] = "ok" if ok else "echec"
            controles.append({"code": "C3", "portee": "semaine", "objet": f"b{bloc}", "resultat": res["c3"],
                              "detail": f"écrit {minutes_en_texte(ecrit)}, calculé {minutes_en_texte(calc)}"})
            if not ok:
                detail = f"écrit {minutes_en_texte(ecrit)}, somme des jours {minutes_en_texte(calc)}"
                ts.signaler("C3", detail)
                for c in champs.values():
                    if c.bloc == bloc and c.type == "total_jour" and c.valeur and c.valeur.etat == "ok":
                        c.signaler("C3", detail)
        semaines.append(res)

    _verifier_alternatives(champs, par_ligne, lignes_res, semaines)

    total_mois = None if any(lr["duree_minutes"] is None for lr in lignes_res) else \
        sum(lr["duree_minutes"] for lr in lignes_res)

    # C8 : salarié
    entete = {"salarie": salarie, "c8": None, "motif": None}
    if not salarie:
        entete.update(c8="echec", motif="salarié non renseigné (option --salarie)")
    elif referentiel is None:
        entete.update(c8="non_verifiable", motif="référentiel des salariés absent : nom non vérifié")
    else:
        ok = _cle_nom(salarie) in referentiel
        entete.update(c8="ok" if ok else "echec", motif=None if ok else MOTIFS["C8"])
    controles.append({"code": "C8", "portee": "entete", "objet": "salarie", "resultat": entete["c8"]})

    return ResultatControles(list(champs.values()), lignes_res, semaines, total_mois, controles, entete)


def _cle_nom(nom: str) -> str:
    import unicodedata
    s = unicodedata.normalize("NFKD", nom).encode("ascii", "ignore").decode().lower()
    return " ".join(sorted(s.replace("-", " ").split()))


def charger_referentiel(chemin, entreprise: str | None = None) -> set[str] | None:
    """CSV « entreprise;nom;prenom ». None si le fichier n'existe pas."""
    import csv
    from pathlib import Path
    p = Path(chemin)
    if not p.exists():
        return None
    noms = set()
    with p.open(encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter=";"):
            if entreprise and r.get("entreprise") and r["entreprise"].strip().lower() != entreprise.strip().lower():
                continue
            noms.add(_cle_nom(f"{r['nom']} {r['prenom']}"))
    return noms


def _controler_ligne(bloc: int, l: int, ligne: dict[str, Champ], cfg: dict, controles: list) -> dict:
    v = {t: c.valeur for t, c in ligne.items()}
    date_c = ligne.get("date")
    jour_attendu = int(date_c.date[8:10]) if date_c and date_c.date else None
    objet = f"b{bloc}l{l}"
    horaires = {t: ligne[t] for t in HORAIRES if t in ligne}

    # Repos et horaires sur la même ligne
    etats = {t: v[t].etat for t in horaires}
    if "repos" in etats.values() and "ok" in etats.values():
        for c in horaires.values():
            c.signaler("C5", "« Repos » et des horaires sur la même ligne")

    # C5 : plages (fin après début, plage complète, pas de chevauchement)
    duree, calculable = 0, True
    for deb, fin in PLAGES:
        cd, cf = ligne.get(deb), ligne.get(fin)
        vd, vf = v.get(deb), v.get(fin)
        if vd is None or vf is None:
            continue
        if not (vd.exploitable and vf.exploitable):
            calculable = False
            continue
        if vd.etat == "ok" and vf.etat == "ok":
            if vf.minutes <= vd.minutes:
                for c in (cd, cf):
                    c.signaler("C5", "heure de fin antérieure ou égale au début")
                calculable = False
            else:
                duree += vf.minutes - vd.minutes
        elif (vd.etat == "ok") != (vf.etat == "ok"):
            for c in (cd, cf):
                c.signaler("C5", "plage horaire incomplète (début ou fin manquant)")
            calculable = False
    vmf, vad = v.get("matin_fin"), v.get("aprem_debut")
    if vmf and vad and vmf.etat == "ok" and vad.etat == "ok" and vad.minutes < vmf.minutes:
        for t in ("matin_fin", "aprem_debut"):
            ligne[t].signaler("C5", "l'après-midi commence avant la fin du matin")
        calculable = False
    controles.append({"code": "C5", "portee": "jour", "objet": objet,
                      "resultat": "echec" if any(m["code"] == "C5" for c in ligne.values() for m in c.motifs)
                      else "ok"})
    travaille = any(v[t].etat == "ok" for t in horaires)

    # C4 : date
    if date_c is not None and jour_attendu is not None:
        vd = date_c.valeur
        if vd.etat == "ok" and vd.minutes != jour_attendu:
            date_c.signaler("C4", f"jour écrit {vd.minutes}, attendu {jour_attendu} d'après le calendrier")
        elif vd.etat == "vide" and travaille:
            date_c.signaler("C4", "date absente sur une ligne travaillée")
        controles.append({"code": "C4", "portee": "jour", "objet": objet,
                          "resultat": "echec" if any(m["code"] == "C4" for m in date_c.motifs) else "ok"})

    # C6 : amplitude
    debuts = [v[t].minutes for t in ("matin_debut", "aprem_debut") if t in v and v[t].etat == "ok"]
    fins = [v[t].minutes for t in ("matin_fin", "aprem_fin") if t in v and v[t].etat == "ok"]
    if debuts and fins:
        amplitude = max(fins) - min(debuts)
        echec = amplitude > cfg["amplitude_max_heures"] * 60
        controles.append({"code": "C6", "portee": "jour", "objet": objet, "resultat": "echec" if echec else "ok"})
        if echec:
            for t, c in ligne.items():
                if t != "date":
                    c.signaler("C6", f"amplitude {minutes_en_texte(amplitude)} > {cfg['amplitude_max_heures']} h")

    # C2 : total du jour
    tj = ligne.get("total_jour")
    duree_finale = duree if calculable else None
    total_ecrit = tj.valeur.minutes if tj and tj.valeur.etat in ("ok", "repos") else None
    c2 = "non_evaluable"
    if total_ecrit is not None and duree_finale is not None:
        c2 = "ok" if total_ecrit == duree_finale else "echec"
        controles.append({"code": "C2", "portee": "jour", "objet": objet, "resultat": c2,
                          "detail": f"écrit {minutes_en_texte(total_ecrit)}, calculé {minutes_en_texte(duree_finale)}"})
        if c2 == "echec":
            for t, c in ligne.items():
                if t != "date":
                    c.signaler("C2", f"écrit {minutes_en_texte(total_ecrit)}, calculé {minutes_en_texte(duree_finale)}")
    return {"bloc": bloc, "ligne": l, "date": date_c.date if date_c else None, "travaille": travaille,
            "duree_minutes": duree_finale, "total_ecrit_minutes": total_ecrit, "c2": c2,
            "repos": any(v[t].etat == "repos" for t in horaires)}


def _duree_ligne(v: dict[str, Valeur]) -> int | None:
    """Durée travaillée d'une ligne, ou None si une plage est incomplète, invalide ou à l'envers."""
    total = 0
    for deb, fin in PLAGES:
        vd, vf = v.get(deb), v.get(fin)
        if vd is None or vf is None:
            continue
        if not (vd.exploitable and vf.exploitable):
            return None
        if vd.etat == "ok" and vf.etat == "ok":
            if vf.minutes <= vd.minutes:
                return None
            total += vf.minutes - vd.minutes
        elif (vd.etat == "ok") != (vf.etat == "ok"):
            return None
    return total


def _verifier_alternatives(champs: dict[str, Champ], par_ligne, lignes_res, semaines) -> None:
    """Une lecture alternative déclarée par un lecteur (« 15h30, ou 13h30 ») est un doute.
    Le champ ne reste vert que si un contrôle VÉRIFIABLE écarte l'alternative :
    calendrier (date), total du jour écrit (C2 réussi), total de la semaine écrit (C3 réussi).
    Sinon il passe en orange : l'opérateur tranche avec la capture."""
    info_ligne = {(lr["bloc"], lr["ligne"]): lr for lr in lignes_res}
    info_sem = {sm["bloc"]: sm for sm in semaines}
    for c in champs.values():
        if c.statut != "vert" or c.valeur is None:
            continue
        alts = []
        for brut in (c.a.alternative, c.b.alternative):
            if brut:
                alt = normaliser(c.type, brut)
                if alt.texte != c.valeur.texte and all(alt.texte != x.texte for _, x in alts):
                    alts.append((brut, alt))
        for brut, alt in alts:
            raison = None
            if alt.etat == "invalide":
                raison = "format invalide"
            elif c.type == "date" and c.date:
                attendu = int(c.date[8:10])
                if c.valeur.minutes == attendu and alt.minutes != attendu:
                    raison = f"calendrier : le {attendu} est attendu sur cette ligne"
            elif c.type in HORAIRES and c.ligne is not None:
                lr = info_ligne[(c.bloc, c.ligne)]
                if lr["c2"] == "ok":
                    v = {t: ch.valeur for t, ch in par_ligne[(c.bloc, c.ligne)].items()}
                    v[c.type] = alt
                    d = _duree_ligne(v)
                    if d is None:
                        raison = "plage horaire impossible avec cette valeur"
                    elif d != lr["total_ecrit_minutes"]:
                        raison = (f"total du jour : donnerait {minutes_en_texte(d)} "
                                  f"au lieu de {minutes_en_texte(lr['total_ecrit_minutes'])} écrit")
            elif c.type == "total_jour" and c.ligne is not None:
                lr = info_ligne[(c.bloc, c.ligne)]
                if lr["c2"] == "ok" and alt.minutes != lr["duree_minutes"]:
                    raison = f"total du jour : les horaires donnent {minutes_en_texte(lr['duree_minutes'])}"
            elif c.type == "total_semaine":
                sm = info_sem.get(c.bloc)
                if sm and sm["c3"] == "ok" and alt.minutes != sm["duree_calculee_minutes"]:
                    raison = f"total semaine : les jours donnent {minutes_en_texte(sm['duree_calculee_minutes'])}"
            if raison:
                c.alternatives_ecartees.append({"alternative": brut, "raison": raison})
            else:
                c.signaler("C1", f"lecture alternative plausible « {brut} », non écartée par les contrôles")
                c.alternative = alt.texte or brut
