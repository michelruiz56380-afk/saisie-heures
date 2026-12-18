"""Étape 4 – comparaison des fiches traitées avec la vérité terrain.

Vérité terrain : un CSV par fiche, nommé <nom du PDF sans extension>_pNN.csv,
séparateur « ; », colonnes : id ; date ; champ ; valeur ; verifie
  - valeur : la valeur exacte, écrite librement (« 7h », « 13h30 », « Repos », vide = case vide) ;
    elle est normalisée avec les mêmes règles que les lectures ;
    « ? » = valeur inconnue : la case n'est pas comparée ;
  - verifie : « oui » si une personne a contrôlé la ligne sur le papier.

Indicateurs affichés : taux de grilles détectées, champs verts faux (critère
le plus important), part de champs verts, liste des erreurs avec leur capture.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

from fiches.regles.normalisation import normaliser

COLONNES = ["id", "date", "champ", "valeur", "verifie"]


def _fiches(sorties: Path):
    for doc in sorted(p for p in sorties.iterdir() if (p / "document.json").exists()):
        d = json.loads((doc / "document.json").read_text(encoding="utf-8"))
        for p in d["pages"]:
            dossier = doc / p["dossier"]
            f = dossier / "fiche.json"
            fiche = json.loads(f.read_text(encoding="utf-8")) if f.exists() else None
            yield d, p, dossier, fiche


def _nom_csv(document: str, page: int) -> str:
    return f"{Path(document).stem}_p{page:02d}.csv"


def ecrire_modeles(sorties: Path, verite: Path) -> list[Path]:
    """Modèle de CSV à remplir : une ligne par champ actif, valeur vide, verifie = non.
    La valeur lue est donnée à titre indicatif dans une colonne séparée, à NE PAS recopier sans contrôle."""
    dest = verite / "modeles"
    dest.mkdir(parents=True, exist_ok=True)
    ecrits = []
    for d, p, _, fiche in _fiches(sorties):
        if not fiche or fiche["statut_traitement"] != "lu":
            continue
        chemin = dest / _nom_csv(d["document"], p["page"])
        with chemin.open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(COLONNES + ["valeur_lue_a_controler"])
            for c in sorted(fiche["champs"], key=lambda c: (c["bloc"], c["ligne"] or 9, c["id"])):
                w.writerow([c["id"], c["date"] or "", c["type"], "", "non", c["valeur"] or ""])
        ecrits.append(chemin)
    return ecrits


def evaluer(sorties: Path, verite: Path) -> dict:
    pages, grilles_ok = 0, 0
    champs_compares = verts = verts_faux = 0
    erreurs, sans_verite, non_verifies, inconnues = [], [], 0, 0
    par_fiche = []
    for d, p, dossier, fiche in _fiches(sorties):
        pages += 1
        if p["statut"] == "grille_reconnue":
            grilles_ok += 1
        if not fiche or fiche["statut_traitement"] != "lu":
            continue
        csv_path = verite / _nom_csv(d["document"], p["page"])
        if not csv_path.exists():
            sans_verite.append(csv_path.name)
            continue
        with csv_path.open(encoding="utf-8") as f:
            vt = {r["id"]: r for r in csv.DictReader(f, delimiter=";")}
        n_comp = n_vert = n_vert_faux = n_faux = 0
        for c in fiche["champs"]:
            r = vt.get(c["id"])
            if r is None:
                continue
            if r["valeur"].strip() == "?":
                inconnues += 1
                continue
            non_verifies += r.get("verifie", "").strip().lower() != "oui"
            vrai = normaliser(c["type"], r["valeur"])
            if vrai.etat == "invalide":
                raise ValueError(f"{csv_path.name} : valeur de vérité terrain invalide pour {c['id']} : {r['valeur']!r}")
            n_comp += 1
            juste = (c["valeur"] or None) == vrai.texte
            if c["statut"] == "vert":
                n_vert += 1
                n_vert_faux += not juste
            if not juste:
                n_faux += 1
                erreurs.append({
                    "fiche": f"{d['document']} p{p['page']}", "id": c["id"], "date": c["date"],
                    "statut": c["statut"], "propose": c["valeur"], "vrai": vrai.texte,
                    "lecture_a": c["lecture_a"]["brut"], "lecture_b": c["lecture_b"]["brut"],
                    "motifs": ",".join(m["code"] for m in c["motifs"]),
                    "capture": str(dossier / c["capture"]) if c["capture"] else None})
        champs_compares += n_comp
        verts += n_vert
        verts_faux += n_vert_faux
        par_fiche.append({"fiche": f"{d['document']} p{p['page']}", "score": fiche["score"], "champs": n_comp,
                          "verts": n_vert, "verts_faux": n_vert_faux, "valeurs_proposees_fausses": n_faux})
    return {
        "pages": pages, "grilles_detectees": grilles_ok,
        "taux_grilles": grilles_ok / pages if pages else None,
        "champs_compares": champs_compares, "verts": verts, "verts_faux": verts_faux,
        "part_verts": verts / champs_compares if champs_compares else None,
        "erreurs": sorted(erreurs, key=lambda e: (e["statut"] != "vert", e["fiche"], e["id"])),
        "par_fiche": par_fiche, "sans_verite": sans_verite, "lignes_non_verifiees": non_verifies,
        "valeurs_inconnues": inconnues,
    }


def _pct(x):
    return "n/a" if x is None else f"{100 * x:.1f} %"


def afficher(r: dict) -> None:
    print("=" * 72)
    print("ÉVALUATION DU LOT 1")
    print("=" * 72)
    print(f"Grilles détectées         : {r['grilles_detectees']}/{r['pages']} ({_pct(r['taux_grilles'])})  [cible >= 95 %]")
    print(f"Champs comparés           : {r['champs_compares']}")
    print(f"Champs VERTS FAUX         : {r['verts_faux']}  [cible : 0, critère le plus important]")
    print(f"Part de champs verts      : {_pct(r['part_verts'])}  [cible >= 70 % sur fiche correcte]")
    for f in r["par_fiche"]:
        print(f"  - {f['fiche']} : score {f['score']}, {f['verts']}/{f['champs']} verts, "
              f"{f['verts_faux']} vert(s) faux, {f['valeurs_proposees_fausses']} valeur(s) proposée(s) fausse(s)")
    if r["lignes_non_verifiees"]:
        print(f"\nATTENTION : {r['lignes_non_verifiees']} ligne(s) de vérité terrain non vérifiée(s) par une personne "
              "(colonne verifie != oui). Les chiffres ci-dessus sont PROVISOIRES.")
    if r["valeurs_inconnues"]:
        print(f"{r['valeurs_inconnues']} case(s) marquée(s) « ? » dans la vérité terrain : non comparée(s).")
    if r["sans_verite"]:
        print(f"\nFiches sans vérité terrain (ignorées) : {', '.join(r['sans_verite'])}")
    print(f"\nErreurs ({len(r['erreurs'])}) – valeur proposée différente de la vérité terrain :")
    for e in r["erreurs"]:
        alerte = "  <<< VERT FAUX" if e["statut"] == "vert" else ""
        print(f"  [{e['statut']:6}] {e['fiche']} {e['id']:22} proposé {e['propose']!s:7} vrai {e['vrai']!s:7} "
              f"(A « {e['lecture_a']} », B « {e['lecture_b']} », {e['motifs'] or '-'}){alerte}")
        print(f"           {e['capture']}")


def main_evaluer(sorties: Path, verite: Path, modele_csv: bool) -> int:
    if modele_csv:
        for p in ecrire_modeles(sorties, verite):
            print(f"Modèle écrit : {p}")
        return 0
    r = evaluer(sorties, verite)
    afficher(r)
    return 1 if r["verts_faux"] else 0
