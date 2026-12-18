"""API FastAPI du lot 2 (préfixe /api) + service de l'interface compilée (frontend/dist).

Authentification : prévue au lot 3. En attendant, l'auteur d'une décision est lu dans l'en-tête
« X-Utilisateur » (saisi dans l'interface, encodé en pourcentage) ; à défaut, « operateur ».
"""
from __future__ import annotations

import threading
from urllib.parse import quote, unquote
from pathlib import Path

import cv2
import json
import os

from fastapi import APIRouter, FastAPI, File, Form, Header, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from fiches.api import export, service
from fiches.api.base import connecter
from fiches.api.traitements import FileTraitements
from fiches.gabarit import RACINE

DIST = RACINE / "frontend" / "dist"
COULEUR_CADRE = (0, 140, 255)       # orange (BGR)


class Salarie(BaseModel):
    salarie: str


def fabrique_lecteur_defaut(mode: str, config: dict):
    """« api » : API Claude, clé lue dans ANTHROPIC_API_KEY. « fichiers » : réponses déjà enregistrées
    (rejeu d'un document déjà lu, ou lecture humaine déposée à la main)."""
    def fabriquer():
        from fiches.lecture.lecteurs import LecteurClaude, LecteurFichiers
        if mode == "fichiers":
            return LecteurFichiers()
        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise RuntimeError("clé ANTHROPIC_API_KEY absente : définissez-la avant de lancer « fiches serveur »")
        return LecteurClaude(config)
    return fabriquer


class NouveauControleur(BaseModel):
    nom: str


class Affectation(BaseModel):
    controleur_id: int | None = None


class Decision(BaseModel):
    decision: str
    valeur: str | None = None
    commentaire: str | None = None


def creer_app(chemin_base: Path | str, dossier_donnees: Path | None = None, lecteur: str = "api",
              fabrique_lecteur=None, config: dict | None = None, authentification: bool = False) -> FastAPI:
    """authentification=True (version en ligne) : chaque requête exige un compte (HTTP Basic) et l'auteur
    des décisions est le nom de ce compte ; l'en-tête X-Utilisateur est alors ignoré."""
    from fiches.config import charger_config
    from fiches.gabarit import Gabarit
    cx = connecter(chemin_base)
    verrou = threading.Lock()       # une seule connexion SQLite : on sérialise les accès
    config = config or charger_config(None)
    traitements = FileTraitements(
        cx, verrou, dossier_donnees or RACINE / "data", fabrique_lecteur or fabrique_lecteur_defaut(lecteur, config),
        config, Gabarit.charger(RACINE / "gabarits" / "decompte_presence_v1.json"))
    app = FastAPI(title="Validation des fiches d'heures", version="0.4.0")
    api = APIRouter(prefix="/api")
    from contextvars import ContextVar
    compte_courant: ContextVar[dict | None] = ContextVar("compte_courant", default=None)

    if authentification:
        from fiches.api.comptes import Authentificateur
        authentif = Authentificateur(cx, verrou)

        @app.middleware("http")
        async def exiger_compte(request: Request, call_next):
            compte = authentif.verifier(request.headers.get("authorization"))
            if compte is None:
                return Response("Identifiant ou mot de passe requis.", status_code=401,
                                headers={"WWW-Authenticate": 'Basic realm="Fiches d\'heures", charset="UTF-8"'})
            compte_courant.set(compte)   # copié dans la tâche et le fil qui traitent la requête
            return await call_next(request)

    def appel(fn, *args, **kw):
        with verrou:
            try:
                return fn(cx, *args, **kw)
            except service.Refus as e:
                raise HTTPException(e.code, str(e)) from None

    def auteur(x_utilisateur: str | None) -> str:
        compte = compte_courant.get()
        if compte:
            return compte["nom"]
        # Encodé en pourcentage par l'interface (un en-tête HTTP n'accepte que l'ASCII : « Hélène »).
        nom = unquote(x_utilisateur or "").strip()
        return nom[:80] if nom else "operateur"

    @api.get("/moi")
    def moi():
        return {"authentification": authentification, **(compte_courant.get() or {})}

    @api.get("/fiches")
    def lister(statut: str | None = None, couleur: str | None = None, entreprise: str | None = None,
               mois: str | None = None, controleur: str | None = None):
        return appel(service.lister_fiches, statut, couleur, entreprise, mois, controleur)

    @api.get("/fiches/{fiche_id}")
    def fiche(fiche_id: int):
        return appel(service.fiche_detail, fiche_id)

    @api.get("/fiches/{fiche_id}/champs")
    def champs(fiche_id: int, filtre: str = Query("a_verifier")):
        return appel(service.champs, fiche_id, filtre)

    @api.post("/champs/{champ_id}/decision")
    def decision(champ_id: int, corps: Decision, x_utilisateur: str | None = Header(None)):
        return appel(service.decider, champ_id, corps.decision, corps.valeur, corps.commentaire,
                     auteur(x_utilisateur))

    @api.post("/champs/{champ_id}/annuler")
    def annuler(champ_id: int, x_utilisateur: str | None = Header(None)):
        return appel(service.annuler, champ_id, auteur(x_utilisateur))

    @api.post("/fiches/{fiche_id}/annuler")
    def annuler_derniere(fiche_id: int, x_utilisateur: str | None = Header(None)):
        return appel(service.annuler_derniere, fiche_id, auteur(x_utilisateur))

    @api.post("/fiches/{fiche_id}/valider")
    def valider(fiche_id: int, x_utilisateur: str | None = Header(None)):
        return appel(service.valider_fiche, fiche_id, auteur(x_utilisateur))

    @api.put("/fiches/{fiche_id}/salarie")
    def salarie(fiche_id: int, corps: Salarie, x_utilisateur: str | None = Header(None)):
        return appel(service.modifier_salarie, fiche_id, corps.salarie, auteur(x_utilisateur))

    @api.put("/fiches/{fiche_id}/controleur")
    def affecter(fiche_id: int, corps: Affectation, x_utilisateur: str | None = Header(None)):
        return appel(service.affecter_controleur, fiche_id, corps.controleur_id, auteur(x_utilisateur))

    # ------------------------------------------------------------- contrôleurs
    @api.get("/controleurs")
    def controleurs(tous: bool = False):
        return appel(service.lister_controleurs, tous)

    @api.post("/controleurs")
    def creer_controleur(corps: NouveauControleur, x_utilisateur: str | None = Header(None)):
        return appel(service.creer_controleur, corps.nom, auteur(x_utilisateur))

    @api.delete("/controleurs/{controleur_id}")
    def desactiver_controleur(controleur_id: int, x_utilisateur: str | None = Header(None)):
        return appel(service.desactiver_controleur, controleur_id, auteur(x_utilisateur))

    # ------------------------------------------------------------- import
    @api.get("/config")
    def configuration():
        return {"lecteur": lecteur, "cle_api": bool(os.environ.get("ANTHROPIC_API_KEY")),
                "modele": config["lecture"]["modele"]}

    @api.post("/documents")
    async def importer(fichiers: list[UploadFile] = File(...), mois: str = Form(...),
                       entreprise: str | None = Form(None), salaries: str | None = Form(None),
                       controleur_id: int | None = Form(None), x_utilisateur: str | None = Header(None)):
        """Un ou plusieurs fichiers ; salaries = JSON {"1": "Nom Prénom", ...} (nom par page, facultatif)."""
        try:
            noms = {int(k): " ".join(str(v).split()) for k, v in json.loads(salaries or "{}").items() if str(v).strip()}
        except (ValueError, AttributeError):
            raise HTTPException(422, "salaries : JSON {numéro de page: nom} attendu") from None
        resultats = []
        for f in fichiers:
            contenu = await f.read()
            try:
                resultats.append(traitements.deposer(f.filename, contenu, entreprise, mois, noms,
                                                     auteur(x_utilisateur), controleur_id))
            except service.Refus as e:
                resultats.append({"fichier": f.filename, "statut": "refuse", "message": str(e)})
        return resultats

    @api.get("/documents")
    def suivis():
        return traitements.lister()

    @api.get("/documents/{traitement_id}/statut")
    def suivi(traitement_id: int):
        try:
            return traitements.statut(traitement_id)
        except service.Refus as e:
            raise HTTPException(e.code, str(e)) from None

    # ------------------------------------------------------------- exports
    def _fichier(contenu: bytes, media: str, nom: str) -> Response:
        return Response(contenu, media_type=media, headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(nom)}", "Cache-Control": "no-store"})

    @api.get("/fiches/{fiche_id}/export")
    def exporter_fiche(fiche_id: int, format: str = "xlsx", x_utilisateur: str | None = Header(None),
                       utilisateur: str | None = None):
        contenu, media = appel(export.exporter, [fiche_id], format, auteur(x_utilisateur or utilisateur))
        f = appel(service.fiche_detail, fiche_id)
        nom = f"heures_{f['mois']}_{(f['salarie'] or 'salarie').replace(' ', '_')}.{format}"
        return _fichier(contenu, media, nom)

    @api.get("/exports")
    def exporter_mois(mois: str, entreprise: str | None = None, format: str = "xlsx",
                      x_utilisateur: str | None = Header(None), utilisateur: str | None = None):
        ids, reste = appel(export.fiches_du_mois, mois, entreprise)
        if not ids:
            raise HTTPException(409, f"aucune fiche validée pour {mois}"
                                     + (f" ({len(reste)} fiche(s) encore à traiter)" if reste else ""))
        contenu, media = appel(export.exporter, ids, format, auteur(x_utilisateur or utilisateur))
        r = _fichier(contenu, media, f"heures_{mois}{'_' + entreprise.replace(' ', '_') if entreprise else ''}.{format}")
        r.headers["X-Fiches-Non-Validees"] = str(len(reste))
        return r

    # ------------------------------------------------------------- images

    def _dossier_page(fiche_id: int) -> Path:
        with verrou:
            r = cx.execute("SELECT p.dossier, p.chemin_image FROM fiche f JOIN page p ON p.id = f.page_id"
                           " WHERE f.id = ?", (fiche_id,)).fetchone()
        if r is None:
            raise HTTPException(404, "fiche introuvable")
        return Path(r["dossier"])

    def _png(img) -> Response:
        ok, buf = cv2.imencode(".png", img)
        return Response(buf.tobytes(), media_type="image/png", headers={"Cache-Control": "no-store"})

    def _lire_page(dossier: Path):
        img = cv2.imread(str(dossier / "page.png"), cv2.IMREAD_COLOR)
        if img is None:
            raise HTTPException(404, "image de la page introuvable")
        return img

    def _recadrer(img, x, y, w, h, marge_x, marge_y, cadre=None):
        H, W = img.shape[:2]
        x0, y0 = max(0, int(x - marge_x)), max(0, int(y - marge_y))
        x1, y1 = min(W, int(x + w + marge_x)), min(H, int(y + h + marge_y))
        out = img[y0:y1, x0:x1].copy()
        if cadre is not None:
            cx_, cy_, cw, ch = cadre
            cv2.rectangle(out, (int(cx_ - x0) - 2, int(cy_ - y0) - 2), (int(cx_ + cw - x0) + 2, int(cy_ + ch - y0) + 2),
                          COULEUR_CADRE, 3)
        return out

    @api.get("/champs/{champ_id}/capture")
    def capture_champ(champ_id: int):
        """Case découpée avec sa marge (15 % / 50 %), encadrée, telle qu'enregistrée par le circuit."""
        c = appel(service.champ, champ_id)
        chemin = _dossier_page(c["fiche_id"]) / c["chemin_capture"]
        if not chemin.exists():
            raise HTTPException(404, "capture introuvable")
        return FileResponse(chemin, media_type="image/png")

    @api.get("/champs/{champ_id}/contexte")
    def contexte_champ(champ_id: int):
        """Ligne entière du jour (ou bloc-semaine pour un total de semaine), case encadrée en couleur."""
        c = appel(service.champ, champ_id)
        img = _lire_page(_dossier_page(c["fiche_id"]))
        cadre = (c["position_x"], c["position_y"], c["largeur"], c["hauteur"])
        with verrou:
            if c["ligne_jour_id"] is not None:
                r = cx.execute("SELECT x, y, largeur, hauteur FROM ligne_jour WHERE id = ?",
                               (c["ligne_jour_id"],)).fetchone()
                zone = (r["x"], r["y"], r["largeur"], r["hauteur"])
            else:
                r = cx.execute("SELECT MIN(position_x) x0, MIN(position_y) y0, MAX(position_x + largeur) x1,"
                               " MAX(position_y + hauteur) y1 FROM champ WHERE fiche_id = ? AND bloc = ?",
                               (c["fiche_id"], c["bloc"])).fetchone()
                zone = (r["x0"], r["y0"], r["x1"] - r["x0"], r["y1"] - r["y0"])
        return _png(_recadrer(img, *zone, marge_x=12, marge_y=max(10, zone[3] * 0.5) if c["ligne_jour_id"]
                              else 14, cadre=cadre))

    @api.get("/lignes/{ligne_id}/capture")
    def capture_ligne(ligne_id: int, surligner: int | None = None):
        with verrou:
            r = cx.execute("SELECT * FROM ligne_jour WHERE id = ?", (ligne_id,)).fetchone()
        if r is None:
            raise HTTPException(404, "ligne introuvable")
        cadre = None
        if surligner is not None:
            c = appel(service.champ, surligner)
            if c["ligne_jour_id"] != ligne_id:
                raise HTTPException(422, "ce champ n'appartient pas à cette ligne")
            cadre = (c["position_x"], c["position_y"], c["largeur"], c["hauteur"])
        img = _lire_page(_dossier_page(r["fiche_id"]))
        return _png(_recadrer(img, r["x"], r["y"], r["largeur"], r["hauteur"], 12, max(10, r["hauteur"] * 0.5),
                              cadre))

    @api.get("/pages/{page_id}/image")
    def image_page(page_id: int, surligner: int | None = None):
        with verrou:
            r = cx.execute("SELECT f.id AS fiche_id FROM fiche f WHERE f.page_id = ?", (page_id,)).fetchone()
        if r is None:
            raise HTTPException(404, "page introuvable")
        img = _lire_page(_dossier_page(r["fiche_id"]))
        if surligner is not None:
            c = appel(service.champ, surligner)
            if c["fiche_id"] != r["fiche_id"]:
                raise HTTPException(422, "ce champ n'appartient pas à cette page")
            x, y, w, h = c["position_x"], c["position_y"], c["largeur"], c["hauteur"]
            calque = img.copy()
            cv2.rectangle(calque, (x - 4, y - 4), (x + w + 4, y + h + 4), (0, 220, 255), -1)
            img = cv2.addWeighted(calque, 0.35, img, 0.65, 0)
            cv2.rectangle(img, (x - 6, y - 6), (x + w + 6, y + h + 6), COULEUR_CADRE, 4)
        return _png(img)

    app.include_router(api)

    # ------------------------------------------------------------- interface compilée
    if DIST.exists():
        app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

        @app.get("/{chemin:path}", include_in_schema=False)
        def interface(chemin: str):
            if chemin.startswith("api/"):
                return JSONResponse({"detail": "introuvable"}, status_code=404)
            return FileResponse(DIST / "index.html")

    return app
