"""Comptes des testeurs / contrôleurs et authentification HTTP Basic (version en ligne).

Chaque compte est lié à un contrôleur du même nom : ses décisions sont signées de ce nom, et les fiches
peuvent lui être affectées. Les mots de passe sont stockés hachés (PBKDF2-SHA256, sel aléatoire).
Le contrôle se fait à chaque requête ; un cache mémoire évite de recalculer le hachage à chaque image.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import sqlite3
import threading

from fiches.api.base import journaliser, maintenant

ITERATIONS = 240_000
SCHEMA_COMPTES = """
CREATE TABLE IF NOT EXISTS compte (
  id INTEGER PRIMARY KEY, identifiant TEXT NOT NULL UNIQUE COLLATE NOCASE, nom TEXT NOT NULL,
  hash TEXT NOT NULL, sel TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'controleur', actif INTEGER NOT NULL DEFAULT 1,
  controleur_id INTEGER REFERENCES controleur(id), cree_le TEXT NOT NULL);
"""


def _hacher(mot_de_passe: str, sel: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", mot_de_passe.encode(), bytes.fromhex(sel), ITERATIONS).hex()


def preparer(cx: sqlite3.Connection) -> None:
    cx.executescript(SCHEMA_COMPTES)


def creer_compte(cx: sqlite3.Connection, identifiant: str, nom: str, mot_de_passe: str | None = None,
                 role: str = "controleur", auteur: str = "administration") -> tuple[dict, str]:
    """Crée (ou réinitialise) un compte. Renvoie (compte, mot de passe en clair) : un mot de passe est
    généré s'il n'est pas fourni ; il n'est affiché qu'une fois et jamais stocké en clair."""
    from fiches.api.service import Refus, creer_controleur
    preparer(cx)
    identifiant = identifiant.strip().lower()
    nom = " ".join(nom.split())
    if not identifiant or not nom:
        raise Refus("identifiant et nom obligatoires", 422)
    if role not in ("controleur", "admin"):
        raise Refus("rôle : controleur ou admin", 422)
    mot_de_passe = mot_de_passe or secrets.token_urlsafe(9)
    if len(mot_de_passe) < 10:
        raise Refus("mot de passe trop court (10 caractères au moins)", 422)
    k = creer_controleur(cx, nom, auteur)
    sel = secrets.token_hex(16)
    existant = cx.execute("SELECT id FROM compte WHERE identifiant = ?", (identifiant,)).fetchone()
    if existant:
        cx.execute("UPDATE compte SET nom = ?, hash = ?, sel = ?, role = ?, actif = 1, controleur_id = ? WHERE id = ?",
                   (nom, _hacher(mot_de_passe, sel), sel, role, k["id"], existant["id"]))
        journaliser(cx, auteur, "compte_reinitialisation", f"compte:{identifiant}", None, {"nom": nom, "role": role})
    else:
        cx.execute("INSERT INTO compte (identifiant, nom, hash, sel, role, controleur_id, cree_le) VALUES (?,?,?,?,?,?,?)",
                   (identifiant, nom, _hacher(mot_de_passe, sel), sel, role, k["id"], maintenant()))
        journaliser(cx, auteur, "compte_creation", f"compte:{identifiant}", None, {"nom": nom, "role": role})
    return lister_comptes(cx, identifiant)[0], mot_de_passe


def desactiver_compte(cx: sqlite3.Connection, identifiant: str, auteur: str = "administration") -> None:
    preparer(cx)
    cx.execute("UPDATE compte SET actif = 0 WHERE identifiant = ?", (identifiant.strip().lower(),))
    journaliser(cx, auteur, "compte_desactivation", f"compte:{identifiant}", None, None)


def lister_comptes(cx: sqlite3.Connection, identifiant: str | None = None) -> list[dict]:
    preparer(cx)
    sql = "SELECT identifiant, nom, role, actif, controleur_id, cree_le FROM compte"
    args: tuple = ()
    if identifiant:
        sql, args = sql + " WHERE identifiant = ?", (identifiant.strip().lower(),)
    return [{**dict(r), "actif": bool(r["actif"])} for r in cx.execute(sql + " ORDER BY identifiant", args)]


class Authentificateur:
    """Vérifie un en-tête « Authorization: Basic … ». Renvoie le compte ou None."""

    def __init__(self, cx: sqlite3.Connection, verrou: threading.Lock):
        self.cx, self.verrou = cx, verrou
        self._cache: dict[str, tuple[dict, str]] = {}
        with verrou:
            preparer(cx)

    def verifier(self, entete: str | None) -> dict | None:
        if not entete or not entete.lower().startswith("basic "):
            return None
        try:
            identifiant, _, mdp = base64.b64decode(entete[6:]).decode("utf-8").partition(":")
        except (ValueError, UnicodeDecodeError):
            return None
        with self.verrou:
            r = self.cx.execute("SELECT * FROM compte WHERE identifiant = ? AND actif = 1",
                                (identifiant.strip().lower(),)).fetchone()
        if r is None:
            return None
        cle = hashlib.sha256(entete.encode()).hexdigest()
        en_cache = self._cache.get(cle)
        if en_cache and en_cache[1] == r["hash"]:
            return en_cache[0]
        if not hmac.compare_digest(_hacher(mdp, r["sel"]), r["hash"]):
            return None
        compte = {"identifiant": r["identifiant"], "nom": r["nom"], "role": r["role"], "controleur_id": r["controleur_id"]}
        if len(self._cache) > 500:
            self._cache.clear()
        self._cache[cle] = (compte, r["hash"])
        return compte
