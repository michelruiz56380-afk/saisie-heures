"""Circuit de traitement d'un document (étape 2 : sans IA)."""
from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

import cv2

from fiches.gabarit import Gabarit
from fiches.image.decoupage import decouper
from fiches.image.grille import detecter_grille
from fiches.image.image_controle import dessiner
from fiches.image.import_doc import charger_document, empreinte_sha256
from fiches.image.preparation import preparer
from fiches.regles.calendrier import lire_mois


def _arrondir(o):
    if isinstance(o, float):
        return round(o, 1)
    if isinstance(o, (list, tuple)):
        return [_arrondir(v) for v in o]
    if isinstance(o, dict):
        return {k: _arrondir(v) for k, v in o.items()}
    return o


def traiter_document(chemin: Path, gabarit: Gabarit, mois: str, dossier_sorties: Path,
                     entreprise: str | None = None, salaries: dict[int, str] | None = None,
                     lecteur=None, config: dict | None = None, progression=None) -> dict:
    """Sans lecteur : étape 2 seule (grille, découpage, contrôle visuel).
    Avec lecteur : + lectures A et B, normalisation, contrôles, statuts, score -> fiche.json."""
    annee, m = lire_mois(mois)
    sha = empreinte_sha256(chemin)
    dossier_doc = dossier_sorties / f"{sha[:8]}_{chemin.stem}"
    pages_res = []
    signaler = progression or (lambda etape, part: None)
    pages = list(charger_document(chemin))
    for k, page in enumerate(pages):
        dossier = dossier_doc / f"page_{page.numero:02d}"
        part_page = 1 / len(pages)
        signaler(f"page {page.numero}/{len(pages)} : redressement et détection de la grille", k * part_page)
        gris, infos = preparer(page.image, est_photo=page.source == "photo")
        grille = detecter_grille(gris, gabarit)
        zones = decouper(gris, grille, gabarit, annee, m, dossier)
        dossier.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(dossier / "page.png"), gris)
        dessiner(gris, grille, zones, dossier / "controle_grille.png",
                 f"{chemin.name} - page {page.numero} - {mois} - gabarit {gabarit.id} v{gabarit.version}")
        statut = "grille_reconnue" if grille.complete else "grille_non_reconnue"
        res = {
            "page": page.numero,
            "statut": statut,
            "motif": None if grille.complete else "grille non reconnue, saisie manuelle : " + " ; ".join(grille.echecs),
            "salarie": (salaries or {}).get(page.numero),
            "image": {"source": page.source, "dpi": page.dpi, "largeur": gris.shape[1], "hauteur": gris.shape[0],
                      **infos},
            "blocs": [_arrondir({"numero": b.numero, "x": b.x, "y_titre_groupe": b.y_titre_groupe,
                                 "y_sous_titres": b.y_sous_titres, "y_lignes": b.y_lignes,
                                 "y_total_semaine_bas": b.y_total_semaine_bas,
                                 "pointilles_mesures": b.pointilles_mesures,
                                 "avertissements": b.avertissements}) for b in grille.blocs],
            "entete_detecte": grille.entete is not None,
            "zones": [_arrondir(asdict(z)) for z in zones],
            "chemins": {"page": "page.png", "controle": "controle_grille.png"},
        }
        (dossier / "grille.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        if lecteur is not None:
            def sous_etape(etape, part, k=k, n=page.numero):
                signaler(f"page {n}/{len(pages)} : {etape}", (k + 0.1 + 0.9 * part) * part_page)
            res["fiche"] = traiter_lectures(
                gris=gris, grille=grille, zones=zones, gabarit=gabarit, dossier=dossier, lecteur=lecteur,
                config=config, graine=sha, progression=sous_etape, contexte={
                    "document": chemin.name, "empreinte_sha256": sha, "page": page.numero, "mois": mois,
                    "entreprise": entreprise, "salarie": res["salarie"], "dpi": page.dpi,
                    "angle_redressement": infos["angle_redressement"]})
            res["statut_lecture"] = res["fiche"]["statut_traitement"]
        pages_res.append(res)

    resume = {
        "document": chemin.name,
        "empreinte_sha256": sha,
        "traite_le": datetime.now().isoformat(timespec="seconds"),
        "gabarit": {"id": gabarit.id, "version": gabarit.version},
        "mois": mois,
        "entreprise": entreprise,
        "pages": [{"page": p["page"], "statut": p["statut"], "motif": p["motif"], "salarie": p["salarie"],
                   "statut_lecture": p.get("statut_lecture"),
                   "score": (p.get("fiche") or {}).get("score"),
                   "dossier": f"page_{p['page']:02d}"} for p in pages_res],
    }
    (dossier_doc / "document.json").write_text(json.dumps(resume, ensure_ascii=False, indent=1), encoding="utf-8")
    resume["dossier"] = str(dossier_doc)
    resume["_pages"] = pages_res
    return resume


# ------------------------------------------------------------------ étape 3

ORDRE_STATUT = {"rouge": 0, "orange": 1, "vert": 2}


def _valeur_json(v):
    return None if v is None else {"etat": v.etat, "texte": v.texte, "motif": v.motif}


def traiter_lectures(*, gris, grille, zones, gabarit, dossier: Path, lecteur, config: dict, graine: str,
                     contexte: dict, progression=None) -> dict:
    import numpy as np

    from fiches.lecture.demandes import preparer_demandes
    from fiches.regles.controles import analyser, charger_referentiel
    from fiches.regles.score import calculer_score

    base = {**contexte, "gabarit": {"id": gabarit.id, "version": gabarit.version}, "lecteur": lecteur.nom}
    if not grille.complete:
        fiche = {**base, "statut_traitement": "grille_non_reconnue", "couleur": "rouge", "score": None,
                 "motif": "grille non reconnue, saisie manuelle : " + " ; ".join(grille.echecs), "champs": []}
        _ecrire_fiche(dossier, fiche)
        return fiche

    demandes_a, demandes_b = preparer_demandes(gris, grille.blocs, zones, dossier, f"{graine}:{contexte['page']}",
                                               gabarit.decoupage["ligne_jour_debord_gauche"])
    correspondances = json.loads((dossier / "lectures" / "correspondances_B.json").read_text(encoding="utf-8"))
    lectures_a, lectures_b, en_attente = {}, {}, []
    # Les appels (A et B, un par bloc) sont indépendants : on les lance en parallèle.
    from concurrent.futures import ThreadPoolExecutor
    taches = [("A", d) for d in demandes_a] + [("B", d) for d in demandes_b]
    faites = [0]
    signaler = progression or (lambda etape, part: None)
    signaler(f"lectures A et B : 0/{len(taches)}", 0.0)

    def lire(t):
        sorte, d = t
        r = lecteur.lire_a(d) if sorte == "A" else lecteur.lire_b(d)
        faites[0] += 1
        signaler(f"lectures A et B : {faites[0]}/{len(taches)}", faites[0] / len(taches) * 0.95)
        return r

    paralleles = int(((config or {}).get("lecture") or {}).get("paralleles", 4))
    with ThreadPoolExecutor(max_workers=max(1, paralleles)) as ex:
        resultats = list(ex.map(lire, taches))   # la première erreur (réponse rejetée) remonte telle quelle
    for (sorte, d), r in zip(taches, resultats):
        if r is None:
            en_attente.append(str(d.dossier.relative_to(dossier)))
        elif sorte == "A":
            lectures_a.update(r)
        else:
            for n, lec in r.items():
                lectures_b[correspondances[f"b{d.bloc}:{n}"]] = lec
    if en_attente:
        fiche = {**base, "statut_traitement": "lectures_en_attente", "score": None,
                 "demandes_en_attente": en_attente, "champs": []}
        _ecrire_fiche(dossier, fiche)
        return fiche

    referentiel = charger_referentiel(gabarit_racine() / config["referentiel_salaries"], contexte["entreprise"])
    r = analyser(zones, lectures_a, lectures_b, config, contexte["salarie"], referentiel)
    nettete = float(cv2.Laplacian(gris, cv2.CV_64F).var())
    score = calculer_score(grille_complete=grille.complete, dpi=contexte["dpi"], nettete=nettete, champs=r.champs,
                           zones=zones, lignes=r.lignes, semaines=r.semaines, controles=r.controles,
                           entete=r.entete, config=config)
    rect = {z.id: z.rect for z in zones}
    libelles = {z.id: z.libelle_date for z in zones}
    champs_json = []
    for c in sorted(r.champs, key=lambda c: (ORDRE_STATUT[c.statut], c.date or "9999", c.bloc, c.ligne or 9, c.id)):
        x0, y0, x1, y1 = rect[c.id]
        champs_json.append({
            "id": c.id, "type": c.type, "bloc": c.bloc, "ligne": c.ligne, "date": c.date,
            "libelle_date": libelles.get(c.id), "statut": c.statut, "motifs": c.motifs,
            "valeur": c.valeur.texte, "etat_valeur": c.valeur.etat, "alternative": c.alternative,
            "source": c.source, "alternatives_ecartees": c.alternatives_ecartees,
            "lecture_a": {"brut": c.a.brut, "alternative": c.a.alternative, "lisible": c.a.lisible,
                          "normalisee": _valeur_json(c.a.valeur)},
            "lecture_b": {"brut": c.b.brut, "alternative": c.b.alternative, "lisible": c.b.lisible,
                          "normalisee": _valeur_json(c.b.valeur)},
            "position": {"x": round(x0), "y": round(y0), "largeur": round(x1 - x0), "hauteur": round(y1 - y0)},
            "capture": c.capture, "capture_ligne": c.capture_ligne,
            "decision": None, "valeur_finale": None,
        })
    compte = {s: sum(1 for c in r.champs if c.statut == s) for s in ("vert", "orange", "rouge")}
    avertissements = [f"signature absente : {z.id}" for z in zones
                      if z.type.startswith("signature") and z.actif and z.signature != "presente"]
    avertissements += [f"encre sur une ligne hors du mois : {z.id}" for z in zones if "encre sur une ligne hors du mois"
                       in z.avertissements]
    fiche = {
        **base, "statut_traitement": "lu", "statut": "a_traiter",
        "score": score["score"], "couleur": score["couleur"], "score_detail": score["criteres"],
        "nb_champs": len(r.champs), "nb_a_verifier": compte["orange"] + compte["rouge"], "compte_statuts": compte,
        "entete": r.entete, "avertissements_conformite": avertissements,
        "totaux": {"lignes": r.lignes, "semaines": r.semaines, "mois_minutes": r.total_mois_minutes},
        "controles": r.controles, "champs": champs_json,
    }
    _ecrire_fiche(dossier, fiche)
    return fiche


def gabarit_racine() -> Path:
    from fiches.gabarit import RACINE
    return RACINE


def _ecrire_fiche(dossier: Path, fiche: dict) -> None:
    import jsonschema
    from fiches.gabarit import RACINE
    schema = json.loads((RACINE / "schemas" / "fiche_sortie.schema.json").read_text(encoding="utf-8"))
    jsonschema.validate(fiche, schema)
    (dossier / "fiche.json").write_text(json.dumps(fiche, ensure_ascii=False, indent=1), encoding="utf-8")
