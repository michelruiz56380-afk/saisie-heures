"""Exports CSV (paie) et Excel des fiches validées.

Chaque valeur exportée garde son origine (lue automatiquement, validée, modifiée) et peut être
reliée à sa capture et à sa décision (feuille « Traçabilité » de l'Excel).

NB : le cahier des charges demande « la même structure que le classeur de démonstration ».
Ce classeur n'a pas été fourni : la structure ci-dessous est provisoire, à aligner dès réception.
"""
from __future__ import annotations

import csv
import io
import sqlite3

from fiches.api import service
from fiches.api.base import journaliser, maintenant
from datetime import date as _date

from fiches.regles.calendrier import JOURS

COLONNES_JOUR = ["entreprise", "salarie", "mois", "date", "jour", "matin_debut", "matin_fin", "aprem_debut",
                 "aprem_fin", "duree", "heures_decimales", "total_jour_ecrit", "statut_jour", "origine", "fiche"]
ENTETES_JOUR = ["Entreprise", "Salarié", "Mois", "Date", "Jour", "Matin début", "Matin fin", "Après-midi début",
                "Après-midi fin", "Durée (H:MM)", "Heures (décimal)", "Total du jour écrit", "Statut du jour",
                "Origine des valeurs", "N° fiche"]
HORAIRES = ("matin_debut", "matin_fin", "aprem_debut", "aprem_fin")


def origine(c: dict) -> str:
    if c["decision"] == "modifier":
        return "modifié par l'opérateur"
    if c["decision"] == "valider":
        return "validé par l'opérateur"
    if c["decision"] == "refuser":
        return "refusé"
    return "lu automatiquement (2 lectures concordantes)" if c["statut_auto"] == "vert" else "sans décision"


def _hm(minutes: int | None) -> str:
    return "" if minutes is None else f"{minutes // 60}:{minutes % 60:02d}"


def donnees_fiche(cx: sqlite3.Connection, fiche_id: int) -> dict:
    f = service.fiche_detail(cx, fiche_id)
    champs = service.champs(cx, fiche_id, "tous")
    lignes = {(l["bloc"], l["ligne"]): l for l in f["totaux"]["lignes"]}
    par_ligne: dict[tuple[int, int], dict[str, dict]] = {}
    for c in champs:
        if c["ligne"] is not None:
            par_ligne.setdefault((c["bloc"], c["ligne"]), {})[c["type"]] = c
    jours = []
    for cle, cs in sorted(par_ligne.items(), key=lambda kv: (kv[1].get("date", {}).get("date") or "", kv[0])):
        lt = lignes.get(cle, {})
        date = next((c["date"] for c in cs.values() if c["date"]), None)
        vals = {t: (cs[t]["valeur_courante"] if t in cs else None) for t in HORAIRES}
        duree = lt.get("duree_minutes")
        if any(v == "Repos" for v in vals.values()):
            statut = "repos"
        elif duree:
            statut = "travaillé"
        elif duree == 0:
            statut = "non travaillé"
        else:
            statut = "non calculable"
        modifies = [c["libelle"] for c in cs.values() if c["decision"] == "modifier"]
        valides = [c for c in cs.values() if c["decision"] == "valider"]
        orig = ("modifié : " + ", ".join(modifies)) if modifies else (
            "validé par l'opérateur" if valides else "lu automatiquement")
        jours.append({
            "entreprise": f["entreprise"] or "", "salarie": f["salarie"] or "", "mois": f["mois"], "date": date or "",
            "jour": JOURS[_date.fromisoformat(date).weekday()] if date else "",
            **{t: ("" if v in (None, "Vide") else v) for t, v in vals.items()},
            "duree": _hm(duree), "heures_decimales": None if duree is None else round(duree / 60, 2),
            "total_jour_ecrit": _hm(lt.get("total_ecrit_minutes")), "statut_jour": statut, "origine": orig,
            "fiche": fiche_id,
        })
    return {"fiche": f, "champs": champs, "jours": jours}


def verifier_exportable(f: dict) -> None:
    if f["statut"] not in ("validee", "exportee"):
        raise service.Refus("export impossible : la fiche doit d'abord être validée (toutes les cases décidées, "
                            "aucune refusée)")
    if not f["salarie"]:
        raise service.Refus("export impossible : salarié non renseigné")


def marquer_exportee(cx: sqlite3.Connection, fiche_ids: list[int], fmt: str, auteur: str) -> None:
    cx.execute("BEGIN IMMEDIATE")
    try:
        for fid in fiche_ids:
            avant = cx.execute("SELECT statut FROM fiche WHERE id = ?", (fid,)).fetchone()["statut"]
            cx.execute("UPDATE fiche SET statut = 'exportee' WHERE id = ?", (fid,))
            journaliser(cx, auteur, f"export:{fmt}", f"fiche:{fid}", avant, {"statut": "exportee", "le": maintenant()})
        cx.execute("COMMIT")
    except Exception:
        cx.execute("ROLLBACK")
        raise


def csv_jours(lots: list[dict]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\r\n")
    w.writerow(ENTETES_JOUR)
    for lot in lots:
        for j in lot["jours"]:
            w.writerow([("" if j[k] is None else f"{j[k]:.2f}".replace(".", ",")) if k == "heures_decimales" else j[k]
                        for k in COLONNES_JOUR])
    return ("\ufeff" + buf.getvalue()).encode("utf-8")   # BOM : Excel (FR) ouvre le CSV avec les accents


def xlsx(lots: list[dict]) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    gras, fond = Font(bold=True), PatternFill("solid", fgColor="DDE7F3")

    def entete(ws, valeurs):
        ws.append(valeurs)
        for c in ws[ws.max_row]:
            c.font, c.fill = gras, fond
            c.alignment = Alignment(wrap_text=True, vertical="top")
        ws.freeze_panes = f"A{ws.max_row + 1}"   # (ws.cell() créerait une ligne vide)

    def largeurs(ws, tailles):
        for i, t in enumerate(tailles, 1):
            ws.column_dimensions[get_column_letter(i)].width = t

    wb = Workbook()
    ws = wb.active
    ws.title = "Synthèse"
    entete(ws, ["N° fiche", "Entreprise", "Salarié", "Mois", "Statut", "Validée par", "Validée le", "Score",
                "Total du mois (H:MM)", "Total du mois (décimal)", "Jours non calculables", "Avertissements"])
    for lot in lots:
        f = lot["fiche"]
        t = f["totaux"]
        ws.append([f["id"], f["entreprise"], f["salarie"], f["mois"], f["statut_libelle"], f["valide_par"],
                   f["valide_le"], f["score"], _hm(t["mois_minutes"]),
                   None if t["mois_minutes"] is None else round(t["mois_minutes"] / 60, 2),
                   t["jours_non_calculables"], " ; ".join(f["avertissements_conformite"])])
    largeurs(ws, [9, 22, 24, 10, 11, 18, 20, 7, 14, 14, 12, 80])

    ws = wb.create_sheet("Heures par jour")
    entete(ws, ENTETES_JOUR)
    for lot in lots:
        for j in lot["jours"]:
            ws.append([j[k] for k in COLONNES_JOUR])
    largeurs(ws, [22, 24, 9, 12, 10, 11, 11, 11, 11, 11, 10, 11, 14, 40, 8])

    ws = wb.create_sheet("Semaines")
    entete(ws, ["N° fiche", "Salarié", "Semaine (bloc)", "Somme des jours", "Total écrit", "Cohérence (C3)",
                "Jours non calculables"])
    for lot in lots:
        for s in lot["fiche"]["totaux"]["semaines"]:
            ws.append([lot["fiche"]["id"], lot["fiche"]["salarie"], s["bloc"], s["duree_calculee"] or "",
                       s["total_ecrit"] or "", {"ok": "cohérent", "echec": "incohérent"}.get(s["c3"], "non vérifiable"),
                       s["jours_non_calculables"]])
    largeurs(ws, [9, 24, 14, 15, 12, 16, 12])

    ws = wb.create_sheet("Traçabilité")
    entete(ws, ["N° fiche", "Case", "Date", "Champ", "Valeur exportée", "Origine", "Statut automatique",
                "Motifs", "Lecture A", "Lecture B", "Décision", "Par", "Le", "Commentaire", "Capture"])
    for lot in lots:
        for c in sorted(lot["champs"], key=lambda c: (c["date"] or "9999", c["bloc"], c["ligne"] or 99, c["code"])):
            lec = lambda l: "illisible" if l and l.get("lisible") is False else (l or {}).get("brut") or ""  # noqa: E731
            ws.append([lot["fiche"]["id"], c["code"], c["date"] or f"semaine {c['bloc']}", c["libelle"],
                       c["valeur_courante"] or "", origine(c), c["statut_auto"],
                       " ; ".join(f"{m['code']} {m['texte']}" for m in c["motifs"]), lec(c["lecture_a"]),
                       lec(c["lecture_b"]), c["decision"] or "", c["decide_par"] or "", c["decide_le"] or "",
                       c["commentaire"] or "", f"/api/champs/{c['id']}/capture"])
    largeurs(ws, [9, 18, 12, 26, 14, 34, 10, 40, 12, 12, 10, 16, 20, 30, 26])

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def exporter(cx: sqlite3.Connection, fiche_ids: list[int], fmt: str, auteur: str) -> tuple[bytes, str]:
    if fmt not in ("csv", "xlsx"):
        raise service.Refus("format attendu : csv ou xlsx", 422)
    lots = [donnees_fiche(cx, fid) for fid in fiche_ids]
    for lot in lots:
        verifier_exportable(lot["fiche"])
    contenu = csv_jours(lots) if fmt == "csv" else xlsx(lots)
    marquer_exportee(cx, fiche_ids, fmt, auteur)
    return contenu, ("text/csv; charset=utf-8" if fmt == "csv"
                     else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


def fiches_du_mois(cx: sqlite3.Connection, mois: str, entreprise: str | None) -> tuple[list[int], list[dict]]:
    """(fiches exportables, fiches du mois non encore validées)."""
    toutes = service.lister_fiches(cx, mois=mois, entreprise=entreprise)
    pretes = [f["id"] for f in toutes if f["statut"] in ("validee", "exportee") and f["salarie"]]
    reste = [f for f in toutes if f["id"] not in pretes]
    return pretes, reste
