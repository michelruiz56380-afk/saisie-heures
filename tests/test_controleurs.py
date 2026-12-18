"""Contrôleurs : liste, affectation des fiches (à l'import ou dans la liste), filtre, journal, migration."""
import sqlite3
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient

from fiches.api.app import creer_app
from fiches.api.base import charger_sorties, connecter
from sortie_synthetique import creer
from test_import_export import LecteurVide, _attendre, _png

H = {"X-Utilisateur": quote("Responsable Test")}


@pytest.fixture
def client(tmp_path):
    creer(tmp_path / "sorties")
    chemin = tmp_path / "fiches.db"
    charger_sorties(connecter(chemin), tmp_path / "sorties")
    return TestClient(creer_app(chemin)), chemin


def _journal(chemin, action):
    cx = sqlite3.connect(chemin)
    return cx.execute("SELECT utilisateur, objet, valeur_avant, valeur_apres FROM journal WHERE action = ?"
                      " ORDER BY id", (action,)).fetchall()


def test_creer_lister_desactiver(client):
    c, chemin = client
    a = c.post("/api/controleurs", headers=H, json={"nom": "  Claire   Martin "}).json()
    assert a["nom"] == "Claire Martin" and a["actif"]
    # même nom (casse différente) : pas de doublon
    assert c.post("/api/controleurs", headers=H, json={"nom": "claire martin"}).json()["id"] == a["id"]
    assert c.post("/api/controleurs", headers=H, json={"nom": " "}).status_code == 422
    c.post("/api/controleurs", headers=H, json={"nom": "Bruno"})
    assert [k["nom"] for k in c.get("/api/controleurs").json()] == ["Bruno", "Claire Martin"]
    c.delete(f"/api/controleurs/{a['id']}", headers=H)
    assert [k["nom"] for k in c.get("/api/controleurs").json()] == ["Bruno"]
    assert len(c.get("/api/controleurs?tous=true").json()) == 2
    # recréer un contrôleur désactivé le réactive
    assert c.post("/api/controleurs", headers=H, json={"nom": "Claire Martin"}).json()["actif"]
    assert [r[0] for r in _journal(chemin, "controleur_creation")] == ["Responsable Test"] * 2
    assert len(_journal(chemin, "controleur_desactivation")) == 1


def test_affecter_filtrer_et_journal(client):
    c, chemin = client
    k = c.post("/api/controleurs", headers=H, json={"nom": "Claire"}).json()
    assert c.get("/api/fiches/1").json()["controleur"] is None
    f = c.put("/api/fiches/1/controleur", headers=H, json={"controleur_id": k["id"]}).json()
    assert (f["controleur_id"], f["controleur"]) == (k["id"], "Claire")
    assert [x["id"] for x in c.get(f"/api/fiches?controleur={k['id']}").json()] == [1]
    assert c.get("/api/fiches?controleur=aucun").json() == []
    assert c.get("/api/controleurs").json()[0]["nb_fiches_ouvertes"] == 1
    c.put("/api/fiches/1/controleur", headers=H, json={"controleur_id": None})
    assert len(c.get("/api/fiches?controleur=aucun").json()) == 1
    assert _journal(chemin, "affectation") == [("Responsable Test", "fiche:1", None, "Claire"),
                                               ("Responsable Test", "fiche:1", "Claire", None)]
    assert c.put("/api/fiches/1/controleur", headers=H, json={"controleur_id": 999}).status_code == 404
    c.delete(f"/api/controleurs/{k['id']}", headers=H)
    r = c.put("/api/fiches/1/controleur", headers=H, json={"controleur_id": k["id"]})
    assert r.status_code == 422 and "désactivé" in r.json()["detail"]


def test_fiche_exportee_figee(client):
    c, chemin = client
    k = c.post("/api/controleurs", headers=H, json={"nom": "Claire"}).json()
    sqlite3.connect(chemin, isolation_level=None).execute("UPDATE fiche SET statut = 'exportee' WHERE id = 1")
    r = c.put("/api/fiches/1/controleur", headers=H, json={"controleur_id": k["id"]})
    assert r.status_code == 409


def test_import_affecte_toutes_les_fiches(tmp_path, gabarit):
    c = TestClient(creer_app(tmp_path / "fiches.db", tmp_path / "data", fabrique_lecteur=LecteurVide))
    k = c.post("/api/controleurs", headers=H, json={"nom": "Claire"}).json()
    r = c.post("/api/documents", headers=H, data={"mois": "2026-07", "controleur_id": str(k["id"])},
               files=[("fichiers", ("scan.png", _png(gabarit), "image/png"))]).json()
    assert r[0]["controleur"] == "Claire"
    s = _attendre(c, r[0]["id"])
    assert s["statut"] == "termine", s
    assert c.get(f"/api/fiches/{s['fiches'][0]}").json()["controleur"] == "Claire"
    # contrôleur inconnu : import refusé avant tout traitement
    r = c.post("/api/documents", headers=H, data={"mois": "2026-07", "controleur_id": "999"},
               files=[("fichiers", ("autre.png", _png(gabarit), "image/png"))]).json()
    assert r[0]["statut"] == "refuse" and "contrôleur" in r[0]["message"]


def test_migration_base_v030(tmp_path):
    """Une base créée par la v0.3.0 (sans colonne controleur_id) est complétée à l'ouverture."""
    chemin = tmp_path / "ancienne.db"
    cx = sqlite3.connect(chemin)
    cx.executescript("CREATE TABLE fiche (id INTEGER PRIMARY KEY, page_id INTEGER, mois TEXT NOT NULL,"
                     " couleur TEXT NOT NULL, statut TEXT, statut_traitement TEXT NOT NULL);"
                     "CREATE TABLE traitement (id INTEGER PRIMARY KEY, nom_fichier TEXT NOT NULL,"
                     " empreinte_sha256 TEXT NOT NULL, chemin TEXT NOT NULL, mois TEXT NOT NULL,"
                     " statut TEXT NOT NULL, progression REAL NOT NULL DEFAULT 0, cree_le TEXT NOT NULL);"
                     "INSERT INTO fiche VALUES (1, 1, '2026-07', 'vert', 'a_traiter', 'lu');")
    cx.close()
    cx = connecter(chemin)
    assert "controleur_id" in {r["name"] for r in cx.execute("PRAGMA table_info(fiche)")}
    assert "controleur_id" in {r["name"] for r in cx.execute("PRAGMA table_info(traitement)")}
    assert cx.execute("SELECT mois FROM fiche").fetchone()["mois"] == "2026-07"


def test_authentification(tmp_path):
    import base64
    from fiches.api.base import connecter as cnx
    from fiches.api.comptes import creer_compte
    chemin = tmp_path / "f.db"
    _, mdp = creer_compte(cnx(chemin), "claire", "Claire Martin")
    c = TestClient(creer_app(chemin, authentification=True))
    assert c.get("/api/fiches").status_code == 401
    assert "Basic" in c.get("/").headers["www-authenticate"]
    faux = {"Authorization": "Basic " + base64.b64encode(b"claire:mauvais").decode()}
    assert c.get("/api/fiches", headers=faux).status_code == 401
    bon = {"Authorization": "Basic " + base64.b64encode(f"claire:{mdp}".encode()).decode(),
           "X-Utilisateur": quote("Usurpateur")}
    moi = c.get("/api/moi", headers=bon).json()
    assert moi["nom"] == "Claire Martin" and moi["authentification"]
    # le compte crée son contrôleur ; l'auteur journalisé est le compte, pas l'en-tête X-Utilisateur
    assert [k["nom"] for k in c.get("/api/controleurs", headers=bon).json()] == ["Claire Martin"]
    c.post("/api/controleurs", headers=bon, json={"nom": "Bruno"})
    j = sqlite3.connect(chemin).execute("SELECT utilisateur FROM journal WHERE objet LIKE 'controleur:%'"
                                        " ORDER BY id DESC").fetchone()
    assert j[0] == "Claire Martin"
