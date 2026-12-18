"""Parcours réel côté serveur : import d'un fichier, traitement en tâche de fond, validation, exports."""
import io
import time
from urllib.parse import quote

import cv2
import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

import formulaire_synthetique as fs
from fiches.api.app import creer_app
from fiches.api.base import charger_sorties, connecter
from fiches.lecture.lecteurs import Lecture
from sortie_synthetique import creer

H = {"X-Utilisateur": quote("Opératrice Test")}


class LecteurVide:
    """Lecteur factice : chaque case envoyée est lue « vide » par A et B (aucune IA)."""
    nom = "factice"

    def lire_a(self, d):
        return {i: Lecture("", None, True) for i in d.ids}

    def lire_b(self, d):
        return {n: Lecture("", None, True) for n in d.numeros}


def _attendre(client, tid, delai=60):
    fin = time.time() + delai
    while time.time() < fin:
        s = client.get(f"/api/documents/{tid}/statut").json()
        if s["statut"] in ("termine", "erreur"):
            return s
        time.sleep(0.2)
    raise AssertionError("traitement trop long")


@pytest.fixture
def client_import(tmp_path, gabarit):
    app = creer_app(tmp_path / "fiches.db", tmp_path / "data", fabrique_lecteur=LecteurVide)
    return TestClient(app)


def _png(gabarit) -> bytes:
    img = fs.dessiner(gabarit, {(1, 4, "matin_debut"): "8h", (1, 4, "matin_fin"): "12h"})
    return cv2.imencode(".png", img)[1].tobytes()


def test_import_traitement_et_chargement(client_import, gabarit):
    c = client_import
    contenu = _png(gabarit)
    r = c.post("/api/documents", headers=H, data={"mois": "2026-07", "entreprise": "SARL Test",
                                                   "salaries": '{"1": "Martin  Claire"}'},
               files=[("fichiers", ("scan juillet.png", contenu, "image/png"))]).json()
    assert r[0]["statut"] == "en_attente"
    s = _attendre(c, r[0]["id"])
    assert s["statut"] == "termine", s
    assert s["progression"] == 1.0 and len(s["fiches"]) == 1
    f = c.get(f"/api/fiches/{s['fiches'][0]}").json()
    assert (f["entreprise"], f["salarie"], f["mois"]) == ("SARL Test", "Martin Claire", "2026-07")
    assert f["nb_champs"] > 150
    # même fichier une seconde fois : refusé (empreinte SHA-256)
    r2 = c.post("/api/documents", headers=H, data={"mois": "2026-07"},
                files=[("fichiers", ("copie.png", contenu, "image/png"))]).json()
    assert r2[0]["statut"] == "refuse" and "déjà été importé" in r2[0]["message"]
    assert c.get("/api/documents").json()[0]["id"] == s["id"]


@pytest.mark.parametrize("nom,mois,attendu", [("a.docx", "2026-07", "format"), ("a.png", "juillet", "Mois invalide"),
                                              ("a.png", "2026-13", "Mois invalide")])
def test_import_refuse(client_import, gabarit, nom, mois, attendu):
    r = client_import.post("/api/documents", headers=H, data={"mois": mois},
                           files=[("fichiers", (nom, _png(gabarit), "application/octet-stream"))]).json()
    assert r[0]["statut"] == "refuse" and attendu in r[0]["message"]


def test_import_sans_cle_api_echoue_proprement(tmp_path, gabarit, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    c = TestClient(creer_app(tmp_path / "f.db", tmp_path / "data", lecteur="api"))
    r = c.post("/api/documents", headers=H, data={"mois": "2026-07"},
               files=[("fichiers", ("a.png", _png(gabarit), "image/png"))]).json()
    s = _attendre(c, r[0]["id"])
    assert s["statut"] == "erreur" and "ANTHROPIC_API_KEY" in s["message"]


# ------------------------------------------------------------------ exports

@pytest.fixture
def client(tmp_path):
    creer(tmp_path / "sorties")
    charger_sorties(connecter(tmp_path / "fiches.db"), tmp_path / "sorties")
    return TestClient(creer_app(tmp_path / "fiches.db", tmp_path / "data", fabrique_lecteur=LecteurVide))


def _tout_decider(client):
    for ch in client.get("/api/fiches/1/champs").json():
        if ch["code"] == "b1l5.aprem_fin":
            client.post(f"/api/champs/{ch['id']}/decision", json={"decision": "modifier", "valeur": "17:00"}, headers=H)
        elif ch["code"] == "b1l3.matin_fin":
            client.post(f"/api/champs/{ch['id']}/decision", json={"decision": "modifier", "valeur": "12:00"}, headers=H)
        else:
            client.post(f"/api/champs/{ch['id']}/decision", json={"decision": "valider"}, headers=H)


def test_export_bloque_tant_que_non_validee(client):
    r = client.get("/api/fiches/1/export?format=csv", headers=H)
    assert r.status_code == 409 and "validée" in r.json()["detail"]
    assert client.get("/api/exports?mois=2026-07&format=csv").status_code == 409


def test_export_csv(client):
    _tout_decider(client)
    assert client.post("/api/fiches/1/valider", headers=H).status_code == 200
    r = client.get("/api/fiches/1/export?format=csv", headers=H)
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    texte = r.content.decode("utf-8-sig")
    lignes = [l.split(";") for l in texte.strip().split("\r\n")]
    assert lignes[0][:5] == ["Entreprise", "Salarié", "Mois", "Date", "Jour"]
    l1 = next(l for l in lignes if l[3] == "2026-07-01")
    assert l1[4:12] == ["mercredi", "08:00", "12:00", "14:00", "18:00", "8:00", "8,00", "8:00"]
    assert l1[12] == "travaillé" and l1[13].startswith("modifié : Matin – heure de fin")
    l2 = next(l for l in lignes if l[3] == "2026-07-02")
    assert l2[5] == "Repos" and l2[12] == "repos" and l2[13] == "lu automatiquement"
    l3 = next(l for l in lignes if l[3] == "2026-07-03")
    assert l3[9:11] == ["7:00", "7,00"]
    f = client.get("/api/fiches/1").json()
    assert f["statut"] == "exportee"
    # Après export : plus aucune décision ni annulation.
    ch = client.get("/api/fiches/1/champs").json()[0]
    assert client.post(f"/api/champs/{ch['id']}/annuler", headers=H).status_code == 409


def test_export_xlsx_et_mois(client):
    _tout_decider(client)
    client.post("/api/fiches/1/valider", headers=H)
    r = client.get("/api/exports?mois=2026-07&format=xlsx&utilisateur=" + quote("Hélène"))
    assert r.status_code == 200 and r.headers["x-fiches-non-validees"] == "0"
    wb = load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames == ["Synthèse", "Heures par jour", "Semaines", "Traçabilité"]
    syn = list(wb["Synthèse"].values)
    assert syn[1][2] == "Durand Alice" and syn[1][8] == "15:00" and syn[1][9] == 15
    tr = list(wb["Traçabilité"].values)
    modif = next(l for l in tr if l[1] == "b1l3.matin_fin")
    assert (modif[4], modif[5], modif[10], modif[11]) == ("12:00", "modifié par l'opérateur", "modifier",
                                                         "Opératrice Test")
    sem = list(wb["Semaines"].values)
    assert sem[1][5] == "cohérent"


def test_modifier_salarie(client, tmp_path):
    r = client.put("/api/fiches/1/salarie", json={"salarie": "  Bernard   Paul "}, headers=H).json()
    assert r["salarie"] == "Bernard Paul"
    assert client.put("/api/fiches/1/salarie", json={"salarie": " "}, headers=H).status_code == 422
    j = connecter(tmp_path / "fiches.db").execute("SELECT * FROM journal WHERE action = 'salarie'").fetchone()
    assert j["valeur_avant"] == "Durand Alice" and j["valeur_apres"] == "Bernard Paul"
