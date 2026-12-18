"""Lot 2 : chargement en base, API de validation, décisions, annulation, recalcul en direct, journal."""
import sqlite3
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient

from fiches.api.app import creer_app
from fiches.api.base import charger_sorties, connecter
from sortie_synthetique import creer

H = {"X-Utilisateur": quote("Opératrice Test")}


@pytest.fixture
def base(tmp_path):
    creer(tmp_path / "sorties")
    chemin = tmp_path / "fiches.db"
    rapport = charger_sorties(connecter(chemin), tmp_path / "sorties")
    assert "fiche 1 chargée" in rapport[0]
    return chemin


@pytest.fixture
def client(base):
    return TestClient(creer_app(base))


def _id(client, code, filtre="tous"):
    return next(c["id"] for c in client.get(f"/api/fiches/1/champs?filtre={filtre}").json() if c["code"] == code)


def _ligne(totaux, l):
    return next(x for x in totaux["lignes"] if x["ligne"] == l)


def test_chargement_idempotent(tmp_path, base):
    rapport = charger_sorties(connecter(base), tmp_path / "sorties")
    assert rapport == ["synthetique.pdf : déjà en base (même empreinte), ignoré"]


def test_liste_et_entete(client):
    fiches = client.get("/api/fiches").json()
    assert len(fiches) == 1
    f = fiches[0]
    assert (f["entreprise"], f["salarie"], f["mois"], f["statut"]) == ("SARL Test", "Durand Alice", "2026-07",
                                                                       "a_traiter")
    assert f["nb_a_verifier"] == 6 and f["nb_champs"] == 19 and f["nb_restants"] == 6
    d = client.get("/api/fiches/1").json()
    assert d["avertissements_conformite"] == ["signature absente : b1.signature_employeur"]
    assert _ligne(d["totaux"], 3)["c2"] == "echec"
    assert _ligne(d["totaux"], 5)["duree_minutes"] is None
    assert d["totaux"]["semaines"][0]["c3"] == "non_evaluable"
    assert d["totaux"]["mois_minutes"] is None


def test_filtre_et_ordre(client):
    a_verif = client.get("/api/fiches/1/champs").json()
    assert [c["statut_auto"] for c in a_verif][0] == "rouge"           # rouge en tête
    assert all(c["statut_auto"] != "vert" for c in a_verif)
    assert len(client.get("/api/fiches/1/champs?filtre=tous").json()) == 19
    assert client.get("/api/fiches/1/champs?filtre=nimporte").status_code == 422
    mf = next(c for c in a_verif if c["code"] == "b1l3.matin_fin")
    assert (mf["valeur_proposee"], mf["alternative"], mf["pourquoi"]) == ("11:00", "12:00",
                                                                          "deux lectures différentes")


def test_modifier_recalcule_en_direct(client):
    r = client.post(f"/api/champs/{_id(client, 'b1l3.matin_fin')}/decision",
                    json={"decision": "modifier", "valeur": "12h"}, headers=H).json()
    assert r["champ"]["valeur_finale"] == "12:00"                      # saisie normalisée
    assert _ligne(r["totaux"], 3) | {} == {**_ligne(r["totaux"], 3), "duree_minutes": 480, "c2": "ok"}
    assert r["fiche"]["statut"] == "en_cours"
    assert r["totaux"]["semaines"][0]["c3"] == "non_evaluable"         # l5 toujours inconnue
    r = client.post(f"/api/champs/{_id(client, 'b1l5.aprem_fin')}/decision",
                    json={"decision": "modifier", "valeur": "17:00"}, headers=H).json()
    s = r["totaux"]["semaines"][0]
    assert (s["duree_calculee"], s["total_ecrit"], s["c3"]) == ("15:00", "15:00", "ok")
    assert r["totaux"]["mois"] == "15:00"


@pytest.mark.parametrize("saisie", ["25:00", "12:75", "abc", "", "1234"])
def test_modifier_saisie_invalide(client, saisie):
    r = client.post(f"/api/champs/{_id(client, 'b1l3.matin_fin')}/decision",
                    json={"decision": "modifier", "valeur": saisie}, headers=H)
    assert r.status_code == 422
    assert client.get("/api/fiches/1").json()["statut"] == "a_traiter"   # rien n'a été enregistré


def test_modifier_repos_et_vide(client):
    cid = _id(client, "b1l5.aprem_fin")
    assert client.post(f"/api/champs/{cid}/decision", json={"decision": "modifier", "valeur": "vide"},
                       headers=H).json()["champ"]["valeur_finale"] == "Vide"
    r = client.post(f"/api/champs/{_id(client, 'b1l5.date')}/decision",
                    json={"decision": "modifier", "valeur": "Repos"}, headers=H)
    assert r.status_code == 422                                          # une date ne vaut pas « Repos »


def test_valider_sans_valeur_lue_refuse(client):
    r = client.post(f"/api/champs/{_id(client, 'b1l5.aprem_fin')}/decision", json={"decision": "valider"},
                    headers=H)
    assert r.status_code == 422 and "Modifier" in r.json()["detail"]


def test_refuser_exige_un_commentaire_et_bloque_la_validation(client):
    cid = _id(client, "b1l5.aprem_fin")
    assert client.post(f"/api/champs/{cid}/decision", json={"decision": "refuser", "commentaire": "  "},
                       headers=H).status_code == 422
    r = client.post(f"/api/champs/{cid}/decision", json={"decision": "refuser", "commentaire": "illisible"},
                    headers=H).json()
    assert r["fiche"]["nb_refuses"] == 1
    assert _ligne(r["totaux"], 5)["duree_minutes"] is None              # valeur refusée = inconnue
    for c in client.get("/api/fiches/1/champs").json():
        if c["decision"] is None:
            client.post(f"/api/champs/{c['id']}/decision", json={"decision": "valider"}, headers=H)
    v = client.post("/api/fiches/1/valider", headers=H)
    assert v.status_code == 409 and "refusée" in v.json()["detail"]


def test_validation_de_la_fiche(client):
    assert client.post("/api/fiches/1/valider", headers=H).status_code == 409   # cases sans décision
    for c in client.get("/api/fiches/1/champs").json():
        if c["code"] == "b1l5.aprem_fin":
            client.post(f"/api/champs/{c['id']}/decision", json={"decision": "modifier", "valeur": "17:00"},
                        headers=H)
        else:
            assert client.post(f"/api/champs/{c['id']}/decision", json={"decision": "valider"},
                               headers=H).status_code == 200
    d = client.post("/api/fiches/1/valider", headers=H).json()
    assert d["statut"] == "validee" and d["valide_par"] == "Opératrice Test"
    # Une décision prise sur une fiche validée la rouvre (tant qu'elle n'est pas exportée), et c'est tracé.
    r = client.post(f"/api/champs/{_id(client, 'b1l3.matin_fin')}/annuler", headers=H).json()
    assert r["fiche"]["statut"] == "en_cours"


def test_annulation_pile_et_ctrl_z(client, base):
    cid = _id(client, "b1l3.matin_fin")
    client.post(f"/api/champs/{cid}/decision", json={"decision": "valider"}, headers=H)
    client.post(f"/api/champs/{cid}/decision", json={"decision": "modifier", "valeur": "12:00"}, headers=H)
    r = client.post(f"/api/champs/{cid}/annuler", headers=H).json()
    assert (r["champ"]["decision"], r["champ"]["valeur_courante"]) == ("valider", "11:00")
    r = client.post("/api/fiches/1/annuler", headers=H).json()          # Ctrl+Z
    assert r["champ"]["decision"] is None and r["champ"]["valeur_courante"] == "11:00"
    assert client.post("/api/fiches/1/annuler", headers=H).status_code == 409

    cx = connecter(base)
    actions = [r["action"] for r in cx.execute("SELECT action FROM journal ORDER BY id")]
    assert actions == ["import", "decision:valider", "decision:modifier", "annulation", "annulation"]
    j = cx.execute("SELECT * FROM journal WHERE action = 'decision:modifier'").fetchone()
    assert j["utilisateur"] == "Opératrice Test" and '"11:00"' in j["valeur_avant"] and "12:00" in j["valeur_apres"]


def test_journal_en_ajout_seul(base):
    cx = connecter(base)
    with pytest.raises(sqlite3.IntegrityError):
        cx.execute("UPDATE journal SET utilisateur = 'x'")
    with pytest.raises(sqlite3.IntegrityError):
        cx.execute("DELETE FROM journal")


def test_images(client):
    cid = _id(client, "b1l3.matin_fin")
    for url in (f"/api/champs/{cid}/capture", f"/api/champs/{cid}/contexte",
                f"/api/champs/{_id(client, 'b1.total_semaine')}/contexte", f"/api/pages/1/image?surligner={cid}"):
        r = client.get(url)
        assert r.status_code == 200 and r.content[:4] == b"\x89PNG", url
    ligne = client.get("/api/fiches/1/champs?filtre=tous").json()
    l3 = next(c["ligne_jour_id"] for c in ligne if c["code"] == "b1l3.date")
    l4 = next(c["ligne_jour_id"] for c in ligne if c["code"] == "b1l4.date")
    assert client.get(f"/api/lignes/{l3}/capture?surligner={cid}").status_code == 200
    assert client.get(f"/api/lignes/{l4}/capture?surligner={cid}").status_code == 422
