"""Ligne de commande.

  fiches grille tests/fixtures/*.pdf --mois 2026-07 [--entreprise "..."] [--salarie 1="..."]
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from fiches.gabarit import RACINE, Gabarit
from fiches.circuit import traiter_document

GABARIT_DEFAUT = RACINE / "gabarits" / "decompte_presence_v1.json"
SORTIES_DEFAUT = RACINE / "data" / "sorties"


def _salaries(valeurs: list[str]) -> dict[int, str]:
    res = {}
    for v in valeurs or []:
        page, _, nom = v.partition("=")
        if not page.isdigit() or not nom.strip():
            raise SystemExit(f"--salarie attend PAGE=NOM, reçu : {v!r}")
        res[int(page)] = nom.strip()
    return res


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="fiches", description="Circuit de traitement et validation des fiches d'heures.")
    sous = p.add_subparsers(dest="commande", required=True)
    g = sous.add_parser("grille", help="Détection de grille, découpage et image de contrôle (sans IA).")
    g.add_argument("fichiers", nargs="+", type=Path)
    g.add_argument("--mois", required=True, help="AAAA-MM, ex. 2026-07")
    g.add_argument("--entreprise")
    g.add_argument("--salarie", action="append", help="PAGE=NOM, ex. 1=\"Grégeois Nicolas\" (répétable)")
    g.add_argument("--gabarit", type=Path, default=GABARIT_DEFAUT)
    g.add_argument("--sorties", type=Path, default=SORTIES_DEFAUT)
    t = sous.add_parser("traiter", help="Circuit complet : grille, lectures A et B, contrôles C1-C8, score.")
    t.add_argument("fichiers", nargs="+", type=Path)
    t.add_argument("--mois", required=True, help="AAAA-MM, ex. 2026-07")
    t.add_argument("--entreprise")
    t.add_argument("--salarie", action="append", help="PAGE=NOM (répétable)")
    t.add_argument("--lecteur", choices=["api", "fichiers"], default="api",
                   help="api : API Claude (ANTHROPIC_API_KEY) ; fichiers : réponses déposées dans lectures/*/reponse.json")
    t.add_argument("--config", type=Path, default=None)
    t.add_argument("--gabarit", type=Path, default=GABARIT_DEFAUT)
    t.add_argument("--sorties", type=Path, default=SORTIES_DEFAUT)

    e = sous.add_parser("evaluer", help="Compare les fiches traitées à la vérité terrain (CSV).")
    e.add_argument("--sorties", type=Path, default=SORTIES_DEFAUT)
    e.add_argument("--verite", type=Path, default=RACINE / "tests" / "verite_terrain")
    e.add_argument("--modele-csv", action="store_true",
                   help="Écrit un modèle de CSV de vérité terrain (à remplir à la main) pour chaque fiche traitée.")
    BASE = RACINE / "data" / "fiches.db"
    c = sous.add_parser("charger", help="Lot 2 : charge les fiches traitées (fiche.json) dans la base SQLite.")
    c.add_argument("sorties", nargs="?", type=Path, default=SORTIES_DEFAUT)
    c.add_argument("--base", type=Path, default=BASE)
    s = sous.add_parser("serveur", help="Lot 2 : lance l'API et l'écran de validation.")
    s.add_argument("--base", type=Path, default=BASE)
    s.add_argument("--hote", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8000)
    s.add_argument("--lecteur", choices=["api", "fichiers"], default="api",
                   help="api : lecture par l'API Claude (ANTHROPIC_API_KEY) ; fichiers : réponses déjà enregistrées")
    s.add_argument("--donnees", type=Path, default=RACINE / "data", help="dossier des imports et des sorties")
    s.add_argument("--config", type=Path, default=None)
    s.add_argument("--authentification", action="store_true",
                   default=os.environ.get("FICHES_AUTHENTIFICATION") == "1",
                   help="exige un compte (version en ligne) ; aussi avec FICHES_AUTHENTIFICATION=1")
    cp = sous.add_parser("compte", help="Comptes des testeurs (version en ligne) : ajouter, liste, desactiver.")
    cp.add_argument("action", choices=["ajouter", "liste", "desactiver"])
    cp.add_argument("identifiant", nargs="?")
    cp.add_argument("--nom", help="nom affiché et signé au journal (ex. « Claire Martin »)")
    cp.add_argument("--admin", action="store_true")
    cp.add_argument("--base", type=Path, default=BASE)
    dm = sous.add_parser("demo", help="Exporte une démonstration statique (données pseudonymisées par défaut).")
    dm.add_argument("--base", type=Path, default=BASE)
    dm.add_argument("--sortie", type=Path, required=True)
    dm.add_argument("--sans-pseudonymisation", action="store_true")
    a = p.parse_args(argv)

    if a.commande == "compte":
        from fiches.api import comptes
        from fiches.api.base import connecter
        a.base.parent.mkdir(parents=True, exist_ok=True)
        cx = connecter(a.base)
        if a.action == "liste":
            for k in comptes.lister_comptes(cx):
                print(f"{k['identifiant']:20} {k['nom']:30} {k['role']:10} {'actif' if k['actif'] else 'désactivé'}")
            return 0
        if not a.identifiant:
            raise SystemExit("identifiant requis")
        if a.action == "desactiver":
            comptes.desactiver_compte(cx, a.identifiant)
            print(f"compte {a.identifiant} désactivé")
            return 0
        k, mdp = comptes.creer_compte(cx, a.identifiant, a.nom or a.identifiant, None,
                                      "admin" if a.admin else "controleur")
        print(f"compte {k['identifiant']} ({k['nom']}) prêt. Mot de passe (affiché une seule fois) : {mdp}")
        return 0

    if a.commande == "demo":
        from fiches.demo import exporter
        d = exporter(a.base, a.sortie, not a.sans_pseudonymisation)
        print(f"{len(d['fiches'])} fiches exportées dans {a.sortie} (pseudonymisé : {d['pseudonymise']})")
        return 0

    if a.commande == "charger":
        from fiches.api.base import charger_sorties, connecter
        a.base.parent.mkdir(parents=True, exist_ok=True)
        for ligne in charger_sorties(connecter(a.base), a.sorties):
            print(ligne)
        return 0
    if a.commande == "serveur":
        import uvicorn
        from fiches.api.app import creer_app
        from fiches.config import charger_config
        a.base.parent.mkdir(parents=True, exist_ok=True)
        if a.lecteur == "api" and not os.environ.get("ANTHROPIC_API_KEY"):
            print("ATTENTION : ANTHROPIC_API_KEY absente : l'écran de validation fonctionne, mais les imports "
                  "échoueront tant que la clé n'est pas définie.")
        print(f"Écran de validation : http://{a.hote}:{a.port}")
        if a.authentification:
            print("Authentification activée : un compte est exigé (fiches compte ajouter …).")
        uvicorn.run(creer_app(a.base, a.donnees, a.lecteur, config=charger_config(a.config),
                              authentification=a.authentification),
                    host=a.hote, port=a.port, proxy_headers=True, forwarded_allow_ips="*")
        return 0

    if a.commande == "evaluer":
        from fiches.evaluation import main_evaluer
        return main_evaluer(a.sorties, a.verite, a.modele_csv)
    if a.commande == "traiter":
        return _traiter(a)

    gabarit = Gabarit.charger(a.gabarit)
    code = 0
    for f in a.fichiers:
        r = traiter_document(f, gabarit, a.mois, a.sorties, a.entreprise, _salaries(a.salarie))
        print(f"{f.name}  ->  {r['dossier']}")
        for pg in r["_pages"]:
            zones = [z for z in pg["zones"] if z["bloc"] and z["ligne"] and z["actif"]]
            a_lire = sum(1 for z in zones if z["lecture"] == "ia" and not z["vide"])
            vides = sum(1 for z in zones if z["vide"])
            sig = [z for z in pg["zones"] if z["type"].startswith("signature") and z["actif"]]
            manq = [z["id"] for z in sig if z["signature"] != "presente"]
            etat = "OK " if pg["statut"] == "grille_reconnue" else "ROUGE"
            print(f"  page {pg['page']} [{etat}] {len(pg['blocs'])}/6 blocs, {len(zones)} cases de jours actives "
                  f"({a_lire} avec encre -> lecture, {vides} vides sans IA)")
            if pg["motif"]:
                print(f"    {pg['motif']}")
                code = 2
            if manq:
                print(f"    signatures non présentes : {', '.join(manq)}")
    return code


def _traiter(a) -> int:
    from fiches.config import charger_config
    from fiches.lecture.lecteurs import LecteurClaude, LecteurFichiers, ReponseInvalide

    config = charger_config(a.config)
    gabarit = Gabarit.charger(a.gabarit)
    if a.lecteur == "api":
        import anthropic
        try:
            lecteur = LecteurClaude(config)
        except anthropic.AnthropicError as e:
            raise SystemExit(f"API Claude indisponible : {e}\n"
                             "Définissez ANTHROPIC_API_KEY, ou utilisez --lecteur fichiers.")
    else:
        lecteur = LecteurFichiers()
    code = 0
    for f in a.fichiers:
        try:
            r = traiter_document(f, gabarit, a.mois, a.sorties, a.entreprise, _salaries(a.salarie), lecteur, config)
        except ReponseInvalide as e:
            print(f"{f.name} : réponse de lecture rejetée ({e}). Rien n'est deviné : corrigez ou relancez la lecture.")
            return 4
        print(f"{f.name}  ->  {r['dossier']}")
        for pg in r["_pages"]:
            fi = pg["fiche"]
            if fi["statut_traitement"] == "grille_non_reconnue":
                print(f"  page {pg['page']} [ROUGE] {fi['motif']}")
                code = max(code, 2)
            elif fi["statut_traitement"] == "lectures_en_attente":
                print(f"  page {pg['page']} : {len(fi['demandes_en_attente'])} demandes de lecture préparées, "
                      f"réponses attendues dans <dossier>/reponse.json :")
                for d in fi["demandes_en_attente"]:
                    print(f"     {pg['page']:02d}/{d}")
                code = max(code, 3)
            else:
                cs = fi["compte_statuts"]
                print(f"  page {pg['page']} : score {fi['score']}/100 ({fi['couleur']}) – "
                      f"{fi['nb_a_verifier']} cases à vérifier sur {fi['nb_champs']} "
                      f"(vert {cs['vert']}, orange {cs['orange']}, rouge {cs['rouge']})")
    return code


if __name__ == "__main__":
    sys.exit(main())
