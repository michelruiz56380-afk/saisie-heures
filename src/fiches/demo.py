"""Export d'une démonstration statique (sans serveur) de l'écran de validation.

Produit un dossier : donnees.json (fiches et champs, état initial sans décision) + une image JPEG
par page. Par défaut les données sont PSEUDONYMISÉES (minimisation RGPD) :
  - entreprise et salariés remplacés par « Entreprise démo », « Salarié A », « Salarié B »… ;
  - sur l'image de la page, l'en-tête (au-dessus du 1er bloc), la colonne des signatures et le bas
    de page sont effacés. Restent visibles : les dates et les horaires manuscrits.
"""
from __future__ import annotations

import json
import string
from pathlib import Path

import cv2

from fiches.api import service
from fiches.api.base import connecter


def _masquer_page(img, grille: dict):
    blocs = grille.get("blocs") or []
    if not blocs:
        return img
    haut = min(b["y_titre_groupe"] for b in blocs)
    bas = max(b["y_total_semaine_bas"] for b in blocs)
    sig = [z["rect"][0] for z in grille.get("zones", []) if z["type"].startswith("signature")]
    out = img.copy()
    out[: max(0, int(haut) - 6)] = 255
    out[int(bas) + 8:] = 255
    if sig:
        out[:, int(min(sig)) - 4:] = 255
    return out


def exporter(base: Path, sortie: Path, pseudonymiser: bool = True) -> dict:
    cx = connecter(base)
    if cx.execute("SELECT COUNT(*) FROM decision").fetchone()[0]:
        raise SystemExit("la base contient déjà des décisions : exportez depuis une base fraîchement chargée")
    sortie.mkdir(parents=True, exist_ok=True)
    lettres = iter(string.ascii_uppercase)
    noms: dict[str, str] = {}
    fiches = []
    for resume in sorted(service.lister_fiches(cx), key=lambda f: f["id"]):
        fid = resume["id"]
        d = service.fiche_detail(cx, fid)
        p = cx.execute("SELECT p.dossier FROM fiche f JOIN page p ON p.id = f.page_id WHERE f.id = ?",
                       (fid,)).fetchone()
        dossier = Path(p["dossier"])
        grille = json.loads((dossier / "grille.json").read_text(encoding="utf-8"))
        img = cv2.imread(str(dossier / "page.png"), cv2.IMREAD_GRAYSCALE)
        if pseudonymiser:
            img = _masquer_page(img, grille)
        nom_image = f"page_{resume['page_id']}.jpg"
        cv2.imwrite(str(sortie / nom_image), img, [cv2.IMWRITE_JPEG_QUALITY, 85])

        champs = service.champs(cx, fid, "tous")
        rows = {r["id"]: r for r in cx.execute(
            "SELECT c.id, c.ordre, l.x, l.y, l.largeur, l.hauteur FROM champ c"
            " LEFT JOIN ligne_jour l ON l.id = c.ligne_jour_id WHERE c.fiche_id = ?", (fid,))}
        for c in champs:
            r = rows[c["id"]]
            c["ordre"] = r["ordre"]
            c["rect_ligne"] = None if r["x"] is None else [r["x"], r["y"], r["largeur"], r["hauteur"]]
        if pseudonymiser:
            if d["salarie"]:
                noms.setdefault(d["salarie"], f"Salarié {next(lettres)}")
            for k in (d, ):
                k["salarie"] = noms.get(k["salarie"]) if k["salarie"] else None
                fictive = resume["document"] == "synthetique.pdf"
                k["entreprise"] = "Fiche fictive (test)" if fictive else ("Entreprise démo" if k["entreprise"] else None)
                k["document"] = f"fiche_demo_{fid}.pdf"
            if d.get("entete"):
                d["entete"] = {**d["entete"], "salarie": d["salarie"]}
        d.pop("totaux", None)
        d.pop("derniere_decision", None)
        fiches.append({"fiche": d, "image": nom_image, "largeur": int(img.shape[1]), "hauteur": int(img.shape[0]),
                       "champs": champs})
    donnees = {"version": 1, "pseudonymise": pseudonymiser, "fiches": fiches}
    (sortie / "donnees.json").write_text(json.dumps(donnees, ensure_ascii=False), encoding="utf-8")
    return donnees
