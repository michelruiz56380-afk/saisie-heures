"""Sortie de circuit synthétique (document.json, grille.json, fiche.json, page.png, captures) pour tester
le lot 2 sans dépendre des fichiers réels de data/.

Bloc 1, juillet 2026 (ligne 3 = mercredi 1er) :
  l3  01/07  08:00–11:00 (A) / 12:00 (B)   14:00–18:00   total « 8h »   -> matin_fin orange (C1), C2 en échec
  l4  02/07  Repos sur toute la ligne                                     -> vert
  l5  03/07  09:00–12:00                    13:00–??      total vide     -> aprem_fin rouge (L0)
  total semaine « 15h »                                                    -> C3 non évaluable (ligne l5 inconnue)
Une fois matin_fin = 12:00 et aprem_fin = 17:00 : l3 = 8:00 (C2 ok), semaine = 15:00 (C3 ok).
"""
from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np

TYPES = ["date", "matin_debut", "matin_fin", "aprem_debut", "aprem_fin", "total_jour"]
X = {"date": 50, "matin_debut": 150, "matin_fin": 250, "aprem_debut": 350, "aprem_fin": 450, "total_jour": 550}
LIGNES = {
    3: ("2026-07-01", "mercredi 1 juillet 2026", ["1", "8h", "11h", "14h", "18h", "8h"]),
    4: ("2026-07-02", "jeudi 2 juillet 2026", ["2", "Repos", "", "", "", ""]),
    5: ("2026-07-03", "vendredi 3 juillet 2026", ["3", "9h", "12h", "13h", None, ""]),
}
NORMALISE = {"1": "1", "2": "2", "3": "3", "8h": "08:00", "11h": "11:00", "14h": "14:00", "18h": "18:00",
             "9h": "09:00", "12h": "12:00", "13h": "13:00", "Repos": "Repos", "": "Vide"}


def _champ(id_, type_, ligne, date, lib, brut_a, brut_b, valeur, etat, statut, motifs, alternative=None):
    y = 100 + 40 * (ligne or 8)
    lec = lambda brut: {"brut": brut, "alternative": None, "lisible": brut is not None,  # noqa: E731
                        "normalisee": None}
    return {"id": id_, "type": type_, "bloc": 1, "ligne": ligne, "date": date, "libelle_date": lib,
            "statut": statut, "motifs": motifs, "valeur": valeur, "etat_valeur": etat, "alternative": alternative,
            "source": "ia", "alternatives_ecartees": [], "lecture_a": lec(brut_a), "lecture_b": lec(brut_b),
            "position": {"x": X.get(type_, 650), "y": y, "largeur": 90, "hauteur": 30},
            "capture": f"captures/cases/{id_}.png", "capture_ligne": f"captures/lignes/b1l{ligne}.png",
            "decision": None, "valeur_finale": None}


def creer(dossier_sorties: Path, sha: str = "a" * 64) -> Path:
    doc = dossier_sorties / f"{sha[:8]}_synthetique"
    page = doc / "page_01"
    (page / "captures" / "cases").mkdir(parents=True)
    champs = []
    for l, (date, lib, bruts) in LIGNES.items():
        for t, brut in zip(TYPES, bruts):
            id_ = f"b1l{l}.{t}"
            motifs, statut, alt = [], "vert", None
            if t in ("total_jour",):
                valeur = {"8h": "8:00", "": "Vide"}[brut]
            else:
                valeur = NORMALISE.get(brut) if brut is not None else None
            etat = {"Vide": "vide", "Repos": "repos", None: "illisible"}.get(valeur, "ok")
            brut_b = brut
            if l == 4 and t in ("matin_fin", "aprem_debut", "aprem_fin"):
                valeur, etat = "Repos", "repos"
            if id_ == "b1l3.matin_fin":
                brut_b, alt, statut = "12h", "12:00", "orange"
                motifs = [{"code": "C1", "texte": "deux lectures différentes", "detail": "A « 11h », B « 12h »"}]
            if l == 3 and t != "date" and id_ != "b1l3.matin_fin":
                statut = "orange"
                motifs = [{"code": "C2", "texte": "total du jour incohérent", "detail": "écrit 8:00, calculé 7:00"}]
            if id_ == "b1l5.aprem_fin":
                statut = "rouge"
                motifs = [{"code": "L0", "texte": "lecture impossible", "detail": None}]
            champs.append(_champ(id_, t, l, date, lib, brut, brut_b, valeur, etat, statut, motifs, alt))
    champs.append(_champ("b1.total_semaine", "total_semaine", None, None, None, "15h", "15h", "15:00", "ok",
                         "vert", []))
    ordre = {"rouge": 0, "orange": 1, "vert": 2}
    champs.sort(key=lambda c: (ordre[c["statut"]], c["date"] or "9999", c["ligne"] or 9, c["id"]))

    img = np.full((600, 800, 3), 255, np.uint8)
    for c in champs:
        p = c["position"]
        cv2.rectangle(img, (p["x"], p["y"]), (p["x"] + p["largeur"], p["y"] + p["hauteur"]), (0, 0, 0), 1)
        cv2.imwrite(str(page / c["capture"]), img[p["y"] - 5:p["y"] + p["hauteur"] + 5,
                                                   p["x"] - 5:p["x"] + p["largeur"] + 5])
    cv2.imwrite(str(page / "page.png"), img)
    compte = {s: sum(1 for c in champs if c["statut"] == s) for s in ("vert", "orange", "rouge")}
    fiche = {"document": "synthetique.pdf", "page": 1, "mois": "2026-07", "entreprise": "SARL Test",
             "salarie": "Durand Alice", "statut_traitement": "lu", "statut": "a_traiter", "score": 62,
             "couleur": "orange", "score_detail": {}, "nb_champs": len(champs),
             "nb_a_verifier": compte["orange"] + compte["rouge"], "compte_statuts": compte,
             "entete": {"salarie": "Durand Alice", "c8": "non_verifiable", "motif": None},
             "avertissements_conformite": ["signature absente : b1.signature_employeur"],
             "totaux": {}, "controles": [{"code": "C2", "portee": "jour", "objet": "b1l3", "resultat": "echec"}],
             "champs": champs}
    (page / "fiche.json").write_text(json.dumps(fiche, ensure_ascii=False), encoding="utf-8")
    (page / "grille.json").write_text(json.dumps({"image": {"angle_redressement": 0.0, "dpi": 300}}),
                                      encoding="utf-8")
    (doc / "document.json").write_text(json.dumps({
        "document": "synthetique.pdf", "empreinte_sha256": sha, "gabarit": {"id": "decompte_presence", "version": "1.0.0"},
        "mois": "2026-07", "entreprise": "SARL Test", "pages": [{"page": 1, "dossier": "page_01"}]}), encoding="utf-8")
    return doc
