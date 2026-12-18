"""Base SQLite (V1) : schéma, connexion et chargement des fiches produites par le circuit (lot 1).

Le journal est en ajout seul : des déclencheurs SQLite refusent toute modification ou suppression.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS controleur (
  id INTEGER PRIMARY KEY, nom TEXT NOT NULL UNIQUE, actif INTEGER NOT NULL DEFAULT 1, cree_le TEXT);
CREATE TABLE IF NOT EXISTS entreprise (
  id INTEGER PRIMARY KEY, nom TEXT NOT NULL UNIQUE);
CREATE TABLE IF NOT EXISTS salarie (
  id INTEGER PRIMARY KEY, entreprise_id INTEGER REFERENCES entreprise(id), nom TEXT NOT NULL,
  prenom TEXT, actif INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS gabarit (
  id INTEGER PRIMARY KEY, nom TEXT NOT NULL, version TEXT NOT NULL, description_grille TEXT,
  UNIQUE (nom, version));
CREATE TABLE IF NOT EXISTS document (
  id INTEGER PRIMARY KEY, nom_fichier TEXT NOT NULL, empreinte_sha256 TEXT NOT NULL UNIQUE,
  importe_par TEXT, importe_le TEXT NOT NULL, statut_traitement TEXT NOT NULL, dossier TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS page (
  id INTEGER PRIMARY KEY, document_id INTEGER NOT NULL REFERENCES document(id), numero INTEGER NOT NULL,
  dossier TEXT NOT NULL, chemin_image TEXT NOT NULL, angle_redressement REAL, qualite_image TEXT,
  UNIQUE (document_id, numero));
CREATE TABLE IF NOT EXISTS fiche (
  id INTEGER PRIMARY KEY, page_id INTEGER NOT NULL UNIQUE REFERENCES page(id),
  gabarit_id INTEGER REFERENCES gabarit(id), entreprise_id INTEGER REFERENCES entreprise(id),
  salarie_id INTEGER REFERENCES salarie(id), salarie_nom TEXT, mois TEXT NOT NULL,
  score INTEGER, couleur TEXT NOT NULL, statut TEXT NOT NULL DEFAULT 'a_traiter',
  statut_traitement TEXT NOT NULL, motif TEXT, score_detail TEXT, entete TEXT, avertissements TEXT,
  compte_statuts TEXT, totaux_lecture TEXT, valide_par TEXT, valide_le TEXT,
  controleur_id INTEGER REFERENCES controleur(id));
CREATE TABLE IF NOT EXISTS ligne_jour (
  id INTEGER PRIMARY KEY, fiche_id INTEGER NOT NULL REFERENCES fiche(id), date TEXT, libelle_date TEXT,
  bloc_semaine INTEGER NOT NULL, ligne INTEGER NOT NULL, chemin_capture_ligne TEXT,
  x INTEGER, y INTEGER, largeur INTEGER, hauteur INTEGER,
  UNIQUE (fiche_id, bloc_semaine, ligne));
CREATE TABLE IF NOT EXISTS champ (
  id INTEGER PRIMARY KEY, fiche_id INTEGER NOT NULL REFERENCES fiche(id),
  ligne_jour_id INTEGER REFERENCES ligne_jour(id), code TEXT NOT NULL, type TEXT NOT NULL,
  bloc INTEGER, ordre INTEGER NOT NULL,
  position_x INTEGER, position_y INTEGER, largeur INTEGER, hauteur INTEGER, chemin_capture TEXT,
  lecture_a_brute TEXT, lecture_a TEXT, lecture_b TEXT, valeur_proposee TEXT, etat_valeur TEXT,
  alternative TEXT, alternatives_ecartees TEXT, source TEXT, statut_auto TEXT NOT NULL, motifs TEXT,
  decision TEXT, valeur_finale TEXT, decide_par TEXT, decide_le TEXT, commentaire TEXT,
  UNIQUE (fiche_id, code));
CREATE TABLE IF NOT EXISTS controle (
  id INTEGER PRIMARY KEY, fiche_id INTEGER NOT NULL REFERENCES fiche(id), code TEXT NOT NULL,
  portee TEXT, objet TEXT, resultat TEXT, detail TEXT);
-- Historique des décisions : sert à l'annulation (pile par champ). Jamais supprimé.
CREATE TABLE IF NOT EXISTS decision (
  id INTEGER PRIMARY KEY, champ_id INTEGER NOT NULL REFERENCES champ(id), decision TEXT NOT NULL,
  valeur_avant TEXT, valeur_apres TEXT, commentaire TEXT, auteur TEXT NOT NULL, horodatage TEXT NOT NULL,
  annulee_par TEXT, annulee_le TEXT);
CREATE TABLE IF NOT EXISTS journal (
  id INTEGER PRIMARY KEY, utilisateur TEXT NOT NULL, action TEXT NOT NULL, objet TEXT NOT NULL,
  valeur_avant TEXT, valeur_apres TEXT, horodatage TEXT NOT NULL);
-- Traitements lancés depuis l'écran d'import (tâches de fond).
CREATE TABLE IF NOT EXISTS traitement (
  id INTEGER PRIMARY KEY, nom_fichier TEXT NOT NULL, empreinte_sha256 TEXT NOT NULL, chemin TEXT NOT NULL,
  entreprise TEXT, mois TEXT NOT NULL, salaries TEXT, statut TEXT NOT NULL, etape TEXT, progression REAL NOT NULL DEFAULT 0,
  message TEXT, document_id INTEGER REFERENCES document(id), fiches TEXT, cree_par TEXT, cree_le TEXT NOT NULL,
  termine_le TEXT, controleur_id INTEGER REFERENCES controleur(id));
CREATE TRIGGER IF NOT EXISTS journal_sans_modification BEFORE UPDATE ON journal
  BEGIN SELECT RAISE(ABORT, 'le journal ne peut pas être modifié'); END;
CREATE TRIGGER IF NOT EXISTS journal_sans_suppression BEFORE DELETE ON journal
  BEGIN SELECT RAISE(ABORT, 'le journal ne peut pas être supprimé'); END;
"""


def maintenant() -> str:
    return datetime.now().isoformat(timespec="seconds")


def connecter(chemin: Path | str) -> sqlite3.Connection:
    cx = sqlite3.connect(str(chemin), check_same_thread=False, isolation_level=None)
    cx.row_factory = sqlite3.Row
    cx.executescript(SCHEMA)
    _migrer(cx)
    return cx


# Colonnes ajoutées après la v0.3.0 : une base existante est complétée sans perte.
COLONNES_AJOUTEES = {"fiche": {"controleur_id": "INTEGER REFERENCES controleur(id)"},
                     "traitement": {"controleur_id": "INTEGER REFERENCES controleur(id)"}}


def _migrer(cx: sqlite3.Connection) -> None:
    for table, cols in COLONNES_AJOUTEES.items():
        existantes = {r["name"] for r in cx.execute(f"PRAGMA table_info({table})")}
        for col, defn in cols.items():
            if col not in existantes:
                cx.execute(f"ALTER TABLE {table} ADD COLUMN {col} {defn}")


def journaliser(cx: sqlite3.Connection, utilisateur: str, action: str, objet: str,
                avant=None, apres=None) -> None:
    def j(v):
        return None if v is None else (v if isinstance(v, str) else json.dumps(v, ensure_ascii=False))
    cx.execute("INSERT INTO journal (utilisateur, action, objet, valeur_avant, valeur_apres, horodatage) "
               "VALUES (?,?,?,?,?,?)", (utilisateur, action, objet, j(avant), j(apres), maintenant()))


def _id(cx, table: str, **cles) -> int:
    where = " AND ".join(f"{k} = ?" for k in cles)
    r = cx.execute(f"SELECT id FROM {table} WHERE {where}", tuple(cles.values())).fetchone()
    if r:
        return r["id"]
    cols = ", ".join(cles)
    return cx.execute(f"INSERT INTO {table} ({cols}) VALUES ({', '.join('?' * len(cles))})",
                      tuple(cles.values())).lastrowid


def _union(rects: list[dict]) -> tuple[int, int, int, int]:
    x0 = min(r["x"] for r in rects)
    y0 = min(r["y"] for r in rects)
    x1 = max(r["x"] + r["largeur"] for r in rects)
    y1 = max(r["y"] + r["hauteur"] for r in rects)
    return x0, y0, x1 - x0, y1 - y0


def charger_sorties(cx: sqlite3.Connection, dossier_sorties: Path, utilisateur: str = "import") -> list[str]:
    """Charge en base chaque document traité (dossier contenant document.json). Un document déjà
    présent (même empreinte SHA-256) n'est jamais réimporté. Renvoie un compte rendu ligne à ligne."""
    rapport = []
    for doc_json in sorted(Path(dossier_sorties).glob("*/document.json")):
        r, _ = charger_dossier(cx, doc_json.parent, utilisateur)
        rapport += r
    return rapport


def charger_dossier(cx: sqlite3.Connection, dossier: Path, utilisateur: str = "import") -> tuple[list[str], int | None]:
    """Charge un document traité. Renvoie (compte rendu, id du document ou None s'il était déjà en base)."""
    dossier = Path(dossier).resolve()
    doc = json.loads((dossier / "document.json").read_text(encoding="utf-8"))
    if cx.execute("SELECT 1 FROM document WHERE empreinte_sha256 = ?", (doc["empreinte_sha256"],)).fetchone():
        return [f"{doc['document']} : déjà en base (même empreinte), ignoré"], None
    rapport = []
    cx.execute("BEGIN")
    try:
        doc_id = cx.execute(
            "INSERT INTO document (nom_fichier, empreinte_sha256, importe_par, importe_le, statut_traitement,"
            " dossier) VALUES (?,?,?,?,?,?)",
            (doc["document"], doc["empreinte_sha256"], utilisateur, maintenant(), "traite", str(dossier))).lastrowid
        gab = _id(cx, "gabarit", nom=doc["gabarit"]["id"], version=doc["gabarit"]["version"])
        ent = _id(cx, "entreprise", nom=doc["entreprise"]) if doc.get("entreprise") else None
        for p in doc["pages"]:
            rapport.append(_charger_page(cx, doc_id, dossier / p["dossier"], p, doc, gab, ent))
        journaliser(cx, utilisateur, "import", f"document:{doc_id}", None,
                    {"fichier": doc["document"], "sha256": doc["empreinte_sha256"]})
        cx.execute("COMMIT")
    except Exception:
        cx.execute("ROLLBACK")
        raise
    return rapport, doc_id


def _charger_page(cx, doc_id: int, dossier_page: Path, p: dict, doc: dict, gab: int, ent: int | None) -> str:
    grille = json.loads((dossier_page / "grille.json").read_text(encoding="utf-8"))
    chemin_fiche = dossier_page / "fiche.json"
    fiche = json.loads(chemin_fiche.read_text(encoding="utf-8")) if chemin_fiche.exists() else None
    page_id = cx.execute(
        "INSERT INTO page (document_id, numero, dossier, chemin_image, angle_redressement, qualite_image)"
        " VALUES (?,?,?,?,?,?)",
        (doc_id, p["page"], str(dossier_page), "page.png", grille["image"].get("angle_redressement"),
         json.dumps(grille["image"], ensure_ascii=False))).lastrowid
    nom = f"{doc['document']} p{p['page']}"
    if fiche is None or fiche["statut_traitement"] == "lectures_en_attente":
        return f"{nom} : lectures non terminées, page enregistrée sans fiche"
    salarie_id = None
    if fiche.get("salarie") and ent is not None:
        r = cx.execute("SELECT id FROM salarie WHERE entreprise_id = ? AND (nom || ' ' || COALESCE(prenom,'')) = ?",
                       (ent, fiche["salarie"])).fetchone()
        salarie_id = r["id"] if r else None
    fiche_id = cx.execute(
        "INSERT INTO fiche (page_id, gabarit_id, entreprise_id, salarie_id, salarie_nom, mois, score, couleur,"
        " statut, statut_traitement, motif, score_detail, entete, avertissements, compte_statuts, totaux_lecture)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (page_id, gab, ent, salarie_id, fiche.get("salarie"), fiche["mois"], fiche.get("score"),
         fiche.get("couleur") or "rouge", "a_traiter", fiche["statut_traitement"], fiche.get("motif"),
         json.dumps(fiche.get("score_detail"), ensure_ascii=False),
         json.dumps(fiche.get("entete"), ensure_ascii=False),
         json.dumps(fiche.get("avertissements_conformite", []), ensure_ascii=False),
         json.dumps(fiche.get("compte_statuts"), ensure_ascii=False),
         json.dumps(fiche.get("totaux"), ensure_ascii=False))).lastrowid
    if fiche["statut_traitement"] != "lu":
        return f"{nom} : {fiche.get('motif') or fiche['statut_traitement']} (fiche rouge, saisie manuelle)"

    par_ligne: dict[tuple[int, int], list[dict]] = {}
    for c in fiche["champs"]:
        if c["ligne"] is not None:
            par_ligne.setdefault((c["bloc"], c["ligne"]), []).append(c)
    lignes_ids = {}
    for (bloc, l), cs in sorted(par_ligne.items()):
        x, y, w, h = _union([c["position"] for c in cs])
        date = next((c["date"] for c in cs if c["date"]), None)
        lib = next((c["libelle_date"] for c in cs if c.get("libelle_date")), None)
        lignes_ids[(bloc, l)] = cx.execute(
            "INSERT INTO ligne_jour (fiche_id, date, libelle_date, bloc_semaine, ligne, chemin_capture_ligne,"
            " x, y, largeur, hauteur) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (fiche_id, date, lib, bloc, l, cs[0].get("capture_ligne"), x, y, w, h)).lastrowid
    for ordre, c in enumerate(fiche["champs"]):
        pos = c["position"]
        cx.execute(
            "INSERT INTO champ (fiche_id, ligne_jour_id, code, type, bloc, ordre, position_x, position_y, largeur,"
            " hauteur, chemin_capture, lecture_a_brute, lecture_a, lecture_b, valeur_proposee, etat_valeur,"
            " alternative, alternatives_ecartees, source, statut_auto, motifs)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (fiche_id, lignes_ids.get((c["bloc"], c["ligne"])), c["id"], c["type"], c["bloc"], ordre,
             pos["x"], pos["y"], pos["largeur"], pos["hauteur"], c["capture"], c["lecture_a"]["brut"],
             json.dumps(c["lecture_a"], ensure_ascii=False), json.dumps(c["lecture_b"], ensure_ascii=False),
             c["valeur"], c["etat_valeur"], c["alternative"],
             json.dumps(c.get("alternatives_ecartees", []), ensure_ascii=False), c["source"], c["statut"],
             json.dumps(c["motifs"], ensure_ascii=False)))
    for k in fiche.get("controles", []):
        cx.execute("INSERT INTO controle (fiche_id, code, portee, objet, resultat, detail) VALUES (?,?,?,?,?,?)",
                   (fiche_id, k["code"], k.get("portee"), k.get("objet"), k.get("resultat"), k.get("detail")))
    return (f"{nom} : fiche {fiche_id} chargée – {fiche['nb_a_verifier']} cases à vérifier sur "
            f"{fiche['nb_champs']}, score {fiche['score']}")
