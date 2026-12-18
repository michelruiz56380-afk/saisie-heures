"""Règles du lot 2 : liste des fiches, champs à décider, décisions, annulation, recalcul, clôture."""
from __future__ import annotations

import json
import sqlite3

from fiches.api.base import journaliser, maintenant
from fiches.regles.normalisation import REPOS, VIDE, normaliser
from fiches.regles.recalcul import recalculer

LIBELLES_CHAMP = {
    "date": "Date",
    "matin_debut": "Matin – heure de début",
    "matin_fin": "Matin – heure de fin",
    "aprem_debut": "Après-midi – heure de début",
    "aprem_fin": "Après-midi – heure de fin",
    "total_jour": "Total du jour",
    "total_semaine": "Total de la semaine",
}
STATUTS_FICHE = {"a_traiter": "À traiter", "en_cours": "En cours", "validee": "Validée", "exportee": "Exportée"}
ORDRE_COULEUR = {"orange": 0, "rouge": 1, "vert": 2}
DECISIONS = ("valider", "modifier", "refuser")


class Refus(Exception):
    """Action refusée par une règle métier (renvoyée en 409 ou 422 par l'API)."""

    def __init__(self, message: str, code: int = 409):
        super().__init__(message)
        self.code = code


def _j(v):
    return json.loads(v) if v else None


# ----------------------------------------------------------------- lecture

def lister_fiches(cx: sqlite3.Connection, statut=None, couleur=None, entreprise=None, mois=None,
                  controleur=None) -> list[dict]:
    """controleur : id d'un contrôleur, ou « aucun » pour les fiches non affectées."""
    sql = ("SELECT f.*, e.nom AS entreprise, d.nom_fichier, p.numero AS page, k.nom AS controleur,"
           " (SELECT COUNT(*) FROM champ c WHERE c.fiche_id = f.id) AS nb_champs,"
           " (SELECT COUNT(*) FROM champ c WHERE c.fiche_id = f.id AND c.statut_auto != 'vert') AS nb_a_verifier,"
           " (SELECT COUNT(*) FROM champ c WHERE c.fiche_id = f.id AND c.statut_auto != 'vert'"
           "   AND c.decision IS NULL) AS nb_restants,"
           " (SELECT COUNT(*) FROM champ c WHERE c.fiche_id = f.id AND c.decision = 'refuser') AS nb_refuses"
           " FROM fiche f JOIN page p ON p.id = f.page_id JOIN document d ON d.id = p.document_id"
           " LEFT JOIN entreprise e ON e.id = f.entreprise_id LEFT JOIN controleur k ON k.id = f.controleur_id"
           " WHERE 1=1")
    args = []
    if controleur == "aucun":
        sql += " AND f.controleur_id IS NULL"
    elif controleur:
        sql += " AND f.controleur_id = ?"
        args.append(int(controleur))
    for col, val in (("f.statut", statut), ("f.couleur", couleur), ("e.nom", entreprise), ("f.mois", mois)):
        if val:
            sql += f" AND {col} = ?"
            args.append(val)
    lignes = [_resume_fiche(r) for r in cx.execute(sql, args).fetchall()]
    # Orange d'abord (ce sont elles qui demandent du travail), puis rouge, puis vert.
    lignes.sort(key=lambda f: (f["statut"] in ("validee", "exportee"), ORDRE_COULEUR.get(f["couleur"], 9),
                               f["mois"], f["entreprise"] or "", f["salarie"] or ""))
    return lignes


def _resume_fiche(r) -> dict:
    return {"id": r["id"], "entreprise": r["entreprise"], "salarie": r["salarie_nom"], "mois": r["mois"],
            "score": r["score"], "couleur": r["couleur"], "statut": r["statut"],
            "statut_libelle": STATUTS_FICHE[r["statut"]], "statut_traitement": r["statut_traitement"],
            "motif": r["motif"], "document": r["nom_fichier"], "page": r["page"], "page_id": r["page_id"],
            "nb_champs": r["nb_champs"], "nb_a_verifier": r["nb_a_verifier"], "nb_restants": r["nb_restants"],
            "nb_refuses": r["nb_refuses"], "controleur_id": r["controleur_id"], "controleur": r["controleur"]}


def _fiche_brute(cx, fiche_id: int):
    r = cx.execute(
        "SELECT f.*, e.nom AS entreprise, d.nom_fichier, p.numero AS page, k.nom AS controleur,"
        " (SELECT COUNT(*) FROM champ c WHERE c.fiche_id = f.id) AS nb_champs,"
        " (SELECT COUNT(*) FROM champ c WHERE c.fiche_id = f.id AND c.statut_auto != 'vert') AS nb_a_verifier,"
        " (SELECT COUNT(*) FROM champ c WHERE c.fiche_id = f.id AND c.statut_auto != 'vert'"
        "   AND c.decision IS NULL) AS nb_restants,"
        " (SELECT COUNT(*) FROM champ c WHERE c.fiche_id = f.id AND c.decision = 'refuser') AS nb_refuses"
        " FROM fiche f JOIN page p ON p.id = f.page_id JOIN document d ON d.id = p.document_id"
        " LEFT JOIN entreprise e ON e.id = f.entreprise_id LEFT JOIN controleur k ON k.id = f.controleur_id"
        " WHERE f.id = ?", (fiche_id,)).fetchone()
    if r is None:
        raise Refus("fiche introuvable", 404)
    return r


def fiche_detail(cx: sqlite3.Connection, fiche_id: int) -> dict:
    r = _fiche_brute(cx, fiche_id)
    controles = [dict(k) for k in cx.execute(
        "SELECT code, portee, objet, resultat, detail FROM controle WHERE fiche_id = ? ORDER BY id", (fiche_id,))]
    return {**_resume_fiche(r), "score_detail": _j(r["score_detail"]), "entete": _j(r["entete"]),
            "avertissements_conformite": _j(r["avertissements"]) or [],
            "compte_statuts": _j(r["compte_statuts"]), "controles_lecture": controles,
            "valide_par": r["valide_par"], "valide_le": r["valide_le"],
            "totaux": totaux(cx, fiche_id), "derniere_decision": _derniere_decision(cx, fiche_id)}


def valeur_courante(c) -> str | None:
    if c["decision"] in ("valider", "modifier"):
        return c["valeur_finale"]
    if c["decision"] == "refuser":
        return None
    return c["valeur_proposee"]


def totaux(cx: sqlite3.Connection, fiche_id: int) -> dict:
    rows = cx.execute("SELECT c.type, c.bloc, c.decision, c.valeur_finale, c.valeur_proposee, l.ligne, l.date"
                      " FROM champ c LEFT JOIN ligne_jour l ON l.id = c.ligne_jour_id WHERE c.fiche_id = ?",
                      (fiche_id,)).fetchall()
    return recalculer([{"type": c["type"], "bloc": c["bloc"], "ligne": c["ligne"], "date": c["date"],
                        "valeur_courante": valeur_courante(c)} for c in rows])


def _champ_json(c) -> dict:
    motifs = _j(c["motifs"]) or []
    return {
        "id": c["id"], "code": c["code"], "type": c["type"], "libelle": LIBELLES_CHAMP.get(c["type"], c["type"]),
        "bloc": c["bloc"], "ligne": c["ligne"], "ligne_jour_id": c["ligne_jour_id"], "date": c["date"],
        "libelle_date": c["libelle_date"] or (f"Semaine {c['bloc']}" if c["type"] == "total_semaine" else None),
        "statut_auto": c["statut_auto"], "motifs": motifs,
        "pourquoi": " ; ".join(dict.fromkeys(m["texte"] for m in motifs)),
        "valeur_proposee": c["valeur_proposee"], "etat_valeur": c["etat_valeur"], "alternative": c["alternative"],
        "alternatives_ecartees": _j(c["alternatives_ecartees"]) or [],
        "lecture_a": _j(c["lecture_a"]), "lecture_b": _j(c["lecture_b"]), "source": c["source"],
        "position": {"x": c["position_x"], "y": c["position_y"], "largeur": c["largeur"], "hauteur": c["hauteur"]},
        "decision": c["decision"], "valeur_finale": c["valeur_finale"], "valeur_courante": valeur_courante(c),
        "decide_par": c["decide_par"], "decide_le": c["decide_le"], "commentaire": c["commentaire"],
        "validable": _validable(c),
    }


def _validable(c) -> bool:
    """« Valider » n'a de sens que si une valeur exploitable a été proposée (jamais de valeur devinée)."""
    return c["valeur_proposee"] is not None and c["etat_valeur"] in ("ok", "vide", "repos")


_SELECT_CHAMP = ("SELECT c.*, l.ligne, l.date, l.libelle_date FROM champ c"
                 " LEFT JOIN ligne_jour l ON l.id = c.ligne_jour_id")


def champs(cx: sqlite3.Connection, fiche_id: int, filtre: str = "a_verifier") -> list[dict]:
    _fiche_brute(cx, fiche_id)
    sql = _SELECT_CHAMP + " WHERE c.fiche_id = ?"
    if filtre == "a_verifier":
        sql += " AND c.statut_auto != 'vert'"
    elif filtre != "tous":
        raise Refus("filtre attendu : a_verifier ou tous", 422)
    if filtre == "tous":
        sql += " ORDER BY c.bloc, COALESCE(l.ligne, 99), c.ordre"
    else:
        sql += " ORDER BY c.ordre"
    return [_champ_json(c) for c in cx.execute(sql, (fiche_id,)).fetchall()]


def champ(cx: sqlite3.Connection, champ_id: int) -> sqlite3.Row:
    c = cx.execute(_SELECT_CHAMP + " WHERE c.id = ?", (champ_id,)).fetchone()
    if c is None:
        raise Refus("champ introuvable", 404)
    return c


# ----------------------------------------------------------------- décisions

def normaliser_saisie(type_case: str, saisie: str | None) -> str:
    """Saisie de l'opérateur (« Modifier ») -> valeur normalisée. Refus explicite si invalide."""
    s = (saisie or "").strip()
    if not s:
        raise Refus("valeur à saisir : HH:MM, « Repos » ou « Vide »", 422)
    if s.lower() == "vide":
        return VIDE
    if s.lower() == "repos":
        if type_case == "date":
            raise Refus("une date ne peut pas valoir « Repos »", 422)
        return REPOS
    v = normaliser(type_case, s)
    if v.etat != "ok":
        attendu = {"date": "un jour du mois (1 à 31)", "total_jour": "une durée H:MM",
                   "total_semaine": "une durée H:MM"}.get(type_case, "une heure HH:MM (00:00 à 23:59)")
        raise Refus(f"saisie « {s} » refusée : {attendu}, « Repos » ou « Vide »", 422)
    return v.texte


def _etat(c) -> dict:
    return {"decision": c["decision"], "valeur": valeur_courante(c), "valeur_finale": c["valeur_finale"],
            "commentaire": c["commentaire"]}


def _fiche_modifiable(cx, fiche_id: int, auteur: str) -> None:
    f = _fiche_brute(cx, fiche_id)
    if f["statut"] == "exportee":
        raise Refus("fiche exportée : plus aucune décision ne peut être prise ni annulée")
    if f["statut"] == "validee":
        cx.execute("UPDATE fiche SET statut = 'en_cours', valide_par = NULL, valide_le = NULL WHERE id = ?",
                   (fiche_id,))
        journaliser(cx, auteur, "reouverture", f"fiche:{fiche_id}", "validee", "en_cours")
    elif f["statut"] == "a_traiter":
        cx.execute("UPDATE fiche SET statut = 'en_cours' WHERE id = ?", (fiche_id,))


def decider(cx: sqlite3.Connection, champ_id: int, decision: str, valeur: str | None, commentaire: str | None,
            auteur: str) -> dict:
    if decision not in DECISIONS:
        raise Refus("décision attendue : valider, modifier ou refuser", 422)
    cx.execute("BEGIN IMMEDIATE")
    try:
        c = champ(cx, champ_id)
        if decision == "valider":
            if not _validable(c):
                raise Refus("aucune valeur exploitable n'a été lue : utilisez « Modifier » ou « Refuser »", 422)
            finale, comm = c["valeur_proposee"], (commentaire or None)
        elif decision == "modifier":
            finale, comm = normaliser_saisie(c["type"], valeur), (commentaire or None)
        else:
            if not (commentaire or "").strip():
                raise Refus("un commentaire est obligatoire pour refuser un champ", 422)
            finale, comm = None, commentaire.strip()
        _fiche_modifiable(cx, c["fiche_id"], auteur)
        avant = _etat(c)
        horo = maintenant()
        cx.execute("UPDATE champ SET decision = ?, valeur_finale = ?, decide_par = ?, decide_le = ?,"
                   " commentaire = ? WHERE id = ?", (decision, finale, auteur, horo, comm, champ_id))
        cx.execute("INSERT INTO decision (champ_id, decision, valeur_avant, valeur_apres, commentaire, auteur,"
                   " horodatage) VALUES (?,?,?,?,?,?,?)",
                   (champ_id, decision, avant["valeur"], finale, comm, auteur, horo))
        journaliser(cx, auteur, f"decision:{decision}", f"champ:{champ_id}:{c['code']}", avant,
                    {"decision": decision, "valeur": finale, "commentaire": comm})
        cx.execute("COMMIT")
    except Exception:
        cx.execute("ROLLBACK")
        raise
    return _reponse(cx, champ_id)


def annuler(cx: sqlite3.Connection, champ_id: int, auteur: str) -> dict:
    """Annule la dernière décision active du champ ; le champ revient à l'état précédent."""
    cx.execute("BEGIN IMMEDIATE")
    try:
        c = champ(cx, champ_id)
        actives = cx.execute("SELECT * FROM decision WHERE champ_id = ? AND annulee_le IS NULL ORDER BY id DESC",
                             (champ_id,)).fetchall()
        if not actives:
            raise Refus("aucune décision à annuler sur ce champ")
        _fiche_modifiable(cx, c["fiche_id"], auteur)
        avant = _etat(c)
        horo = maintenant()
        cx.execute("UPDATE decision SET annulee_par = ?, annulee_le = ? WHERE id = ?", (auteur, horo, actives[0]["id"]))
        prec = actives[1] if len(actives) > 1 else None
        if prec is None:
            cx.execute("UPDATE champ SET decision = NULL, valeur_finale = NULL, decide_par = NULL, decide_le = NULL,"
                       " commentaire = NULL WHERE id = ?", (champ_id,))
        else:
            cx.execute("UPDATE champ SET decision = ?, valeur_finale = ?, decide_par = ?, decide_le = ?,"
                       " commentaire = ? WHERE id = ?",
                       (prec["decision"], prec["valeur_apres"], prec["auteur"], prec["horodatage"],
                        prec["commentaire"], champ_id))
        apres = _etat(champ(cx, champ_id))
        journaliser(cx, auteur, "annulation", f"champ:{champ_id}:{c['code']}", avant, apres)
        cx.execute("COMMIT")
    except Exception:
        cx.execute("ROLLBACK")
        raise
    return _reponse(cx, champ_id)


def _derniere_decision(cx, fiche_id: int) -> dict | None:
    r = cx.execute("SELECT d.id, d.champ_id, d.decision, c.code FROM decision d JOIN champ c ON c.id = d.champ_id"
                   " WHERE c.fiche_id = ? AND d.annulee_le IS NULL ORDER BY d.id DESC LIMIT 1",
                   (fiche_id,)).fetchone()
    return dict(r) if r else None


def annuler_derniere(cx: sqlite3.Connection, fiche_id: int, auteur: str) -> dict:
    """Ctrl+Z : annule la décision la plus récente de la fiche, quel que soit le champ."""
    d = _derniere_decision(cx, fiche_id)
    if d is None:
        raise Refus("aucune décision à annuler sur cette fiche")
    return annuler(cx, d["champ_id"], auteur)


def _reponse(cx, champ_id: int) -> dict:
    c = champ(cx, champ_id)
    f = _fiche_brute(cx, c["fiche_id"])
    return {"champ": _champ_json(c), "totaux": totaux(cx, c["fiche_id"]),
            "fiche": {"id": f["id"], "statut": f["statut"], "statut_libelle": STATUTS_FICHE[f["statut"]],
                      "nb_a_verifier": f["nb_a_verifier"], "nb_restants": f["nb_restants"],
                      "nb_refuses": f["nb_refuses"]},
            "derniere_decision": _derniere_decision(cx, c["fiche_id"])}


def valider_fiche(cx: sqlite3.Connection, fiche_id: int, auteur: str) -> dict:
    f = _fiche_brute(cx, fiche_id)
    if f["statut_traitement"] != "lu":
        raise Refus("fiche sans lecture automatique (grille non reconnue) : saisie manuelle prévue au lot 3")
    if f["statut"] in ("validee", "exportee"):
        raise Refus(f"fiche déjà {STATUTS_FICHE[f['statut']].lower()}")
    if f["nb_restants"]:
        raise Refus(f"{f['nb_restants']} case(s) à vérifier sans décision")
    if f["nb_refuses"]:
        raise Refus(f"{f['nb_refuses']} case(s) refusée(s) : en attente du superviseur")
    cx.execute("BEGIN IMMEDIATE")
    try:
        cx.execute("UPDATE fiche SET statut = 'validee', valide_par = ?, valide_le = ? WHERE id = ?",
                   (auteur, maintenant(), fiche_id))
        journaliser(cx, auteur, "validation_fiche", f"fiche:{fiche_id}", f["statut"], "validee")
        cx.execute("COMMIT")
    except Exception:
        cx.execute("ROLLBACK")
        raise
    return fiche_detail(cx, fiche_id)


def modifier_salarie(cx: sqlite3.Connection, fiche_id: int, nom: str, auteur: str) -> dict:
    """Le nom du salarié est saisi ou corrigé par l'opérateur (référentiel : lot 3). Tracé au journal."""
    f = _fiche_brute(cx, fiche_id)
    nom = " ".join((nom or "").split())
    if not nom:
        raise Refus("nom du salarié vide", 422)
    if f["statut"] == "exportee":
        raise Refus("fiche exportée : le salarié ne peut plus être modifié")
    cx.execute("BEGIN IMMEDIATE")
    try:
        cx.execute("UPDATE fiche SET salarie_nom = ? WHERE id = ?", (nom[:120], fiche_id))
        journaliser(cx, auteur, "salarie", f"fiche:{fiche_id}", f["salarie_nom"], nom[:120])
        cx.execute("COMMIT")
    except Exception:
        cx.execute("ROLLBACK")
        raise
    return fiche_detail(cx, fiche_id)


# ----------------------------------------------------------------- contrôleurs

def lister_controleurs(cx: sqlite3.Connection, tous: bool = False) -> list[dict]:
    sql = ("SELECT k.id, k.nom, k.actif, (SELECT COUNT(*) FROM fiche f WHERE f.controleur_id = k.id"
           " AND f.statut IN ('a_traiter', 'en_cours')) AS nb_fiches_ouvertes FROM controleur k")
    if not tous:
        sql += " WHERE k.actif = 1"
    return [{**dict(r), "actif": bool(r["actif"])} for r in cx.execute(sql + " ORDER BY k.nom COLLATE NOCASE")]


def creer_controleur(cx: sqlite3.Connection, nom: str, auteur: str) -> dict:
    """Crée un contrôleur, ou réactive celui qui porte déjà ce nom. Tracé au journal."""
    nom = " ".join((nom or "").split())[:80]
    if not nom:
        raise Refus("nom du contrôleur vide", 422)
    r = cx.execute("SELECT * FROM controleur WHERE nom = ? COLLATE NOCASE", (nom,)).fetchone()
    cx.execute("BEGIN IMMEDIATE")
    try:
        if r:
            cid = r["id"]
            if not r["actif"]:
                cx.execute("UPDATE controleur SET actif = 1 WHERE id = ?", (cid,))
                journaliser(cx, auteur, "controleur_reactivation", f"controleur:{cid}", None, r["nom"])
        else:
            cid = cx.execute("INSERT INTO controleur (nom, cree_le) VALUES (?, ?)", (nom, maintenant())).lastrowid
            journaliser(cx, auteur, "controleur_creation", f"controleur:{cid}", None, nom)
        cx.execute("COMMIT")
    except Exception:
        cx.execute("ROLLBACK")
        raise
    return next(k for k in lister_controleurs(cx, tous=True) if k["id"] == cid)


def desactiver_controleur(cx: sqlite3.Connection, controleur_id: int, auteur: str) -> dict:
    """Retire un contrôleur des listes de choix. Ses fiches restent affectées (rien n'est effacé)."""
    r = cx.execute("SELECT * FROM controleur WHERE id = ?", (controleur_id,)).fetchone()
    if r is None:
        raise Refus("contrôleur introuvable", 404)
    if r["actif"]:
        cx.execute("BEGIN IMMEDIATE")
        try:
            cx.execute("UPDATE controleur SET actif = 0 WHERE id = ?", (controleur_id,))
            journaliser(cx, auteur, "controleur_desactivation", f"controleur:{controleur_id}", r["nom"], None)
            cx.execute("COMMIT")
        except Exception:
            cx.execute("ROLLBACK")
            raise
    return next(k for k in lister_controleurs(cx, tous=True) if k["id"] == controleur_id)


def _controleur_actif(cx, controleur_id: int | None):
    if controleur_id is None:
        return None
    r = cx.execute("SELECT * FROM controleur WHERE id = ?", (controleur_id,)).fetchone()
    if r is None:
        raise Refus("contrôleur introuvable", 404)
    if not r["actif"]:
        raise Refus(f"le contrôleur « {r['nom']} » est désactivé", 422)
    return r


def affecter_fiches(cx: sqlite3.Connection, fiche_ids: list[int], controleur_id: int | None, auteur: str,
                    transaction: bool = True) -> None:
    """Affecte (ou désaffecte, controleur_id = None) des fiches à un contrôleur. Une ligne de journal par
    fiche (« affectation », avant -> après). Une fiche exportée est figée."""
    k = _controleur_actif(cx, controleur_id)
    if transaction:
        cx.execute("BEGIN IMMEDIATE")
    try:
        for fid in fiche_ids:
            f = _fiche_brute(cx, fid)
            if f["statut"] == "exportee":
                raise Refus("fiche exportée : le contrôleur ne peut plus être changé")
            if f["controleur_id"] == controleur_id:
                continue
            cx.execute("UPDATE fiche SET controleur_id = ? WHERE id = ?", (controleur_id, fid))
            journaliser(cx, auteur, "affectation", f"fiche:{fid}", f["controleur"], k["nom"] if k else None)
        if transaction:
            cx.execute("COMMIT")
    except Exception:
        if transaction:
            cx.execute("ROLLBACK")
        raise


def affecter_controleur(cx: sqlite3.Connection, fiche_id: int, controleur_id: int | None, auteur: str) -> dict:
    affecter_fiches(cx, [fiche_id], controleur_id, auteur)
    return fiche_detail(cx, fiche_id)
