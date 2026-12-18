"""Import de documents depuis l'interface : enregistrement, file de traitement en tâche de fond,
suivi de l'avancement, puis chargement des fiches en base.

Un seul document est traité à la fois (les appels à l'IA d'une même page partent en parallèle,
voir circuit.traiter_lectures). Suffisant en V1 ; à remplacer par une vraie file de tâches au-delà
de quelques centaines de fiches par jour (cahier des charges).
"""
from __future__ import annotations

import hashlib
import json
import queue
import re
import threading
import traceback
from pathlib import Path

from fiches.api.base import charger_dossier, maintenant
from fiches.api.service import Refus

EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png", ".tif", ".tiff", ".heic"}
TAILLE_MAX = 40 * 1024 * 1024


class FileTraitements:
    def __init__(self, cx, verrou: threading.Lock, dossier_donnees: Path, fabrique_lecteur, config: dict,
                 gabarit):
        self.cx, self.verrou = cx, verrou
        self.imports = Path(dossier_donnees) / "imports"
        self.sorties = Path(dossier_donnees) / "sorties"
        self.fabrique_lecteur, self.config, self.gabarit = fabrique_lecteur, config, gabarit
        self.file: queue.Queue[int] = queue.Queue()
        with verrou:   # un traitement interrompu (serveur arrêté) est signalé, jamais laissé « en cours »
            cx.execute("UPDATE traitement SET statut = 'erreur', message = 'interrompu (serveur arrêté) : réimportez'"
                       " WHERE statut IN ('en_attente', 'en_cours')")
        threading.Thread(target=self._boucle, daemon=True, name="traitements").start()

    # ------------------------------------------------------------ dépôt
    def deposer(self, nom: str, contenu: bytes, entreprise: str | None, mois: str, salaries: dict[int, str],
                auteur: str, controleur_id: int | None = None) -> dict:
        from fiches.regles.calendrier import lire_mois
        nom = Path(nom or "document").name
        ext = Path(nom).suffix.lower()
        if ext not in EXTENSIONS:
            raise Refus(f"{nom} : format non pris en charge (PDF, JPG, PNG, TIFF)", 422)
        if ext == ".heic":
            raise Refus(f"{nom} : format HEIC non pris en charge, exportez la photo en JPG", 422)
        if not contenu:
            raise Refus(f"{nom} : fichier vide", 422)
        if len(contenu) > TAILLE_MAX:
            raise Refus(f"{nom} : fichier trop volumineux (40 Mo au plus)", 422)
        try:
            lire_mois(mois)
        except ValueError as e:
            raise Refus(str(e), 422) from None
        sha = hashlib.sha256(contenu).hexdigest()
        with self.verrou:
            from fiches.api.service import _controleur_actif
            _controleur_actif(self.cx, controleur_id)
            if self.cx.execute("SELECT 1 FROM document WHERE empreinte_sha256 = ?", (sha,)).fetchone():
                raise Refus(f"{nom} : ce fichier a déjà été importé (même empreinte SHA-256)")
            if self.cx.execute("SELECT 1 FROM traitement WHERE empreinte_sha256 = ? AND statut IN"
                               " ('en_attente', 'en_cours')", (sha,)).fetchone():
                raise Refus(f"{nom} : ce fichier est déjà en cours de traitement")
        sur = re.sub(r"[^\w.\-]+", "_", Path(nom).stem)[:60] or "document"
        chemin = self.imports / sha[:16] / f"{sur}{ext}"   # le nom d'origine donne le dossier de sortie
        chemin.parent.mkdir(parents=True, exist_ok=True)
        chemin.write_bytes(contenu)
        with self.verrou:
            tid = self.cx.execute(
                "INSERT INTO traitement (nom_fichier, empreinte_sha256, chemin, entreprise, mois, salaries, statut,"
                " etape, cree_par, cree_le, controleur_id) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (nom, sha, str(chemin), (entreprise or "").strip() or None, mois,
                 json.dumps({str(k): v for k, v in salaries.items()}, ensure_ascii=False), "en_attente",
                 "en file d'attente", auteur, maintenant(), controleur_id)).lastrowid
        self.file.put(tid)
        return self.statut(tid)

    # ------------------------------------------------------------ suivi
    def statut(self, tid: int) -> dict:
        with self.verrou:
            r = self.cx.execute("SELECT t.*, k.nom AS controleur FROM traitement t"
                                " LEFT JOIN controleur k ON k.id = t.controleur_id WHERE t.id = ?", (tid,)).fetchone()
        if r is None:
            raise Refus("traitement introuvable", 404)
        return {"id": r["id"], "fichier": r["nom_fichier"], "controleur_id": r["controleur_id"],
                "controleur": r["controleur"], "statut": r["statut"], "etape": r["etape"],
                "progression": round(r["progression"], 3), "message": r["message"], "document_id": r["document_id"],
                "fiches": json.loads(r["fiches"]) if r["fiches"] else [], "entreprise": r["entreprise"],
                "mois": r["mois"], "cree_le": r["cree_le"], "termine_le": r["termine_le"]}

    def lister(self, limite: int = 30) -> list[dict]:
        with self.verrou:
            ids = [r["id"] for r in self.cx.execute("SELECT id FROM traitement ORDER BY id DESC LIMIT ?", (limite,))]
        return [self.statut(i) for i in ids]

    def _maj(self, tid: int, **champs) -> None:
        cols = ", ".join(f"{k} = ?" for k in champs)
        with self.verrou:
            self.cx.execute(f"UPDATE traitement SET {cols} WHERE id = ?", (*champs.values(), tid))

    # ------------------------------------------------------------ travail
    def _boucle(self) -> None:
        while True:
            tid = self.file.get()
            try:
                self._traiter(tid)
            except Exception as e:   # noqa: BLE001 – l'erreur est rapportée à l'opérateur, jamais avalée
                traceback.print_exc()
                self._maj(tid, statut="erreur", message=f"{type(e).__name__} : {e}", termine_le=maintenant())

    def _traiter(self, tid: int) -> None:
        from fiches.circuit import traiter_document
        from fiches.lecture.lecteurs import ReponseInvalide

        with self.verrou:
            r = self.cx.execute("SELECT * FROM traitement WHERE id = ?", (tid,)).fetchone()
        self._maj(tid, statut="en_cours", etape="démarrage", progression=0.0)
        try:
            lecteur = self.fabrique_lecteur()
        except Exception as e:  # noqa: BLE001
            self._maj(tid, statut="erreur", message=f"lecteur indisponible : {e}", termine_le=maintenant())
            return
        salaries = {int(k): v for k, v in json.loads(r["salaries"] or "{}").items()}
        try:
            res = traiter_document(Path(r["chemin"]), self.gabarit, r["mois"], self.sorties, r["entreprise"],
                                   salaries, lecteur, self.config,
                                   progression=lambda etape, part: self._maj(tid, etape=etape,
                                                                             progression=min(0.99, part)))
        except ReponseInvalide as e:
            self._maj(tid, statut="erreur", termine_le=maintenant(),
                      message=f"réponse de lecture rejetée ({e}) : rien n'est deviné, relancez l'import plus tard")
            return
        pages = res["_pages"]
        attente = [p for p in pages if p.get("statut_lecture") == "lectures_en_attente"]
        if attente:
            self._maj(tid, statut="erreur", termine_le=maintenant(),
                      message="lectures non disponibles (mode « fichiers » sans réponses déposées)")
            return
        with self.verrou:
            rapport, doc_id = charger_dossier(self.cx, Path(res["dossier"]), r["cree_par"] or "import")
            fiches = [f["id"] for f in self.cx.execute(
                "SELECT f.id FROM fiche f JOIN page p ON p.id = f.page_id WHERE p.document_id = ? ORDER BY p.numero",
                (doc_id,))] if doc_id else []
            if fiches and r["controleur_id"]:
                from fiches.api.service import Refus as _Refus, affecter_fiches
                try:
                    affecter_fiches(self.cx, fiches, r["controleur_id"], r["cree_par"] or "import")
                except _Refus as e:   # contrôleur désactivé entre-temps : fiches laissées sans affectation
                    rapport.append(f"affectation non faite : {e}")
        rouges = sum(1 for p in pages if p["statut"] != "grille_reconnue")
        msg = f"{len(pages)} page(s) traitée(s), {len(fiches)} fiche(s) créée(s)"
        if rouges:
            msg += f" ; {rouges} page(s) en grille non reconnue (saisie manuelle)"
        self._maj(tid, statut="termine", etape="terminé", progression=1.0, message=msg, document_id=doc_id,
                  fiches=json.dumps(fiches), termine_le=maintenant())
