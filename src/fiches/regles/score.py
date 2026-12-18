"""Score de la fiche sur 100, calculé à partir de mesures vérifiables (jamais
de la « confiance » déclarée par l'IA)."""
from __future__ import annotations


def _part(num: float, den: float) -> float | None:
    return None if den == 0 else num / den


def calculer_score(*, grille_complete: bool, dpi: float, nettete: float, champs, zones, lignes, semaines,
                   controles, entete, config: dict) -> dict:
    cs = config["score"]
    p = cs["poids"]
    detail: dict[str, dict] = {}

    # Qualité de l'image : grille entière (50 %), résolution >= 200 dpi (25 %), netteté (25 %)
    q = 0.5 * grille_complete + 0.25 * min(1.0, (dpi or 0) / 200) + 0.25 * min(1.0, nettete / cs["nettete_reference"])
    detail["qualite_image"] = {"part": round(q, 3), "mesure": {"grille_complete": grille_complete, "dpi": dpi,
                                                               "nettete": round(nettete, 1)}}

    # Lisibilité : part des champs lus par l'IA où les deux lectures concordent
    lus = [c for c in champs if c.source == "ia"]
    concordants = [c for c in lus if c.a.valeur.texte == c.b.valeur.texte and c.a.valeur.etat != "illisible"]
    lis = _part(len(concordants), len(lus))
    detail["lisibilite"] = {"part": lis, "mesure": f"{len(concordants)}/{len(lus)} champs concordants"}

    # Respect des cases : part des cases écrites dont l'encre ne sort pas nettement de la case
    ecrites = [z for z in zones if z.lecture == "ia" and z.actif and z.vide is False]
    dans = [z for z in ecrites if not z.deborde]
    rc = _part(len(dans), len(ecrites))
    detail["respect_cases"] = {"part": rc, "mesure": f"{len(dans)}/{len(ecrites)} cases sans débordement"}

    # Complétude : totaux présents (40 %), signatures présentes (40 %), nom reconnu (20 %)
    travaillees = [l for l in lignes if l["travaille"]]
    avec_total = [l for l in travaillees if l["total_ecrit_minutes"] is not None]
    sig = [z for z in zones if z.type.startswith("signature") and z.actif]
    sig_ok = [z for z in sig if z.signature == "presente"]
    t_part = _part(len(avec_total), len(travaillees)) or 0.0
    s_part = _part(len(sig_ok), len(sig)) or 0.0
    nom = 1.0 if entete["c8"] == "ok" else 0.0
    comp = 0.4 * t_part + 0.4 * s_part + 0.2 * nom
    detail["completude"] = {"part": round(comp, 3), "mesure": {
        "totaux_journaliers": f"{len(avec_total)}/{len(travaillees)}",
        "signatures": f"{len(sig_ok)}/{len(sig)}", "nom_reconnu": entete["c8"]}}

    # Vérifiabilité : lignes recoupées par un total (50 %), contrôles C2-C3 réussis (50 %)
    c23 = [c for c in controles if c["code"] in ("C2", "C3") and c["resultat"] in ("ok", "echec")]
    c23_ok = [c for c in c23 if c["resultat"] == "ok"]
    recoupe = _part(len(avec_total), len(travaillees)) or 0.0
    reussite = _part(len(c23_ok), len(c23)) or 0.0
    verif = 0.5 * recoupe + 0.5 * reussite
    detail["verifiabilite"] = {"part": round(verif, 3), "mesure": {
        "lignes_recoupees": f"{len(avec_total)}/{len(travaillees)}", "controles_C2_C3": f"{len(c23_ok)}/{len(c23)}"}}

    total = 0.0
    for cle, d in detail.items():
        part = d["part"] if d["part"] is not None else 0.0
        d["points"] = round(p[cle] * part, 1)
        d["sur"] = p[cle]
        total += d["points"]
    total = round(total)
    couleur = "vert" if total >= cs["seuil_vert"] else "orange" if total >= cs["seuil_orange"] else "rouge"
    return {"score": total, "couleur": couleur, "criteres": detail}
