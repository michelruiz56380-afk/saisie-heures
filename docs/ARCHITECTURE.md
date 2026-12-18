# Architecture – Outil de validation des fiches d'heures manuscrites

Version 0.3.0 : lots 1 et 2 du cahier des charges (`SPEC.md`), plus l'écran d'import et les exports CSV/Excel
(avancés depuis le lot 3 pour permettre un test de bout en bout).

## Vue d'ensemble

```
 PDF / photo ──► écran d'import (ou CLI « fiches traiter ») ──► file de traitement en tâche de fond
                ──► circuit de traitement (Python)
                   import ─ préparation ─ grille ─ découpage ─ cases vides
                   ─ lecture A (bloc) ─ lecture B (cases isolées, mélangées)
                   ─ normalisation ─ contrôles C1–C8 ─ statuts ─ score
                           │
                           ▼  data/sorties/<sha8>_<fichier>/page_NN/fiche.json + captures
                 « fiches charger » ──► SQLite (data/fiches.db)
                           │
                           ▼
                 API FastAPI (/api)  ◄──►  interface React (frontend/)
                 décisions, annulation,     liste, écran de validation,
                 recalcul, journal          pop-up, raccourcis clavier
                           │
                           ▼
                 exports CSV (paie) et Excel – fiches validées seulement
```

Principe directeur : **aucune valeur devinée**. Un champ n'est vert que si deux lectures
indépendantes concordent, que la valeur est valide et qu'aucun contrôle de sa ligne n'échoue.
Toute incertitude remonte en orange ou en rouge, devant un humain.

## Arborescence

| Chemin | Rôle |
| --- | --- |
| `SPEC.md` | Cahier des charges (référence fonctionnelle) |
| `config.yaml` | Paramètres : modèle d'IA, seuils des contrôles, poids du score |
| `gabarits/decompte_presence_v1.json` | Description du formulaire (blocs, colonnes, marges, seuils d'encre) |
| `schemas/` | Schémas JSON du gabarit et de la sortie `fiche.json` |
| `src/fiches/cli.py` | Ligne de commande `fiches` (grille, traiter, evaluer, charger, serveur, demo) |
| `src/fiches/circuit.py` | Enchaînement du traitement d'un document, écriture de `fiche.json` |
| `src/fiches/image/` | Import (PyMuPDF/Pillow), préparation (redressement, perspective), détection de grille, mesure d'encre, découpage, image de contrôle |
| `src/fiches/lecture/` | Consignes et schémas imposés à l'IA, préparation des demandes A et B, lecteurs (API Claude ou fichiers) |
| `src/fiches/regles/` | Calendrier, normalisation, contrôles C1–C8, score, recalcul en direct |
| `src/fiches/evaluation.py` | Comparaison à la vérité terrain (`tests/verite_terrain/*.csv`) |
| `src/fiches/api/` | Lot 2 : base SQLite (`base.py`), règles des décisions (`service.py`), API FastAPI (`app.py`) |
| `src/fiches/api/traitements.py` | Import : contrôle du fichier (format, taille, doublon SHA-256), file de traitement, suivi de l'avancement, chargement en base |
| `src/fiches/api/export.py` | Exports CSV (une ligne par jour) et Excel (Synthèse, Heures par jour, Semaines, Traçabilité) |
| `src/fiches/demo.py` | Export d'une démonstration statique pseudonymisée |
| `frontend/` | Interface React + TypeScript + Vite + Tailwind ; `src/demo.ts` = API simulée pour la version de test |
| `tests/` | Tests pytest (normalisation, contrôles, grille, lecteurs, API, recalcul…) |
| `frontend/e2e/parcours.cjs` | Parcours clavier de bout en bout (Playwright) |

## Circuit de traitement (lot 1)

1. **Import** (`image/import_doc.py`) : empreinte SHA-256 ; un PDF scanné est extrait à sa résolution native (pas de sur-échantillonnage), sinon rendu à 300 dpi ; photos redressées selon l'EXIF.
2. **Préparation** (`image/preparation.py`) : niveaux de gris, binarisation adaptative, angle mesuré sur les traits horizontaux (Hough), rotation ; correction de perspective pour les photos.
3. **Grille** (`image/grille.py`) : extraction des traits, détection des 6 blocs-semaines par bandes, sélection de 10 traits horizontaux réguliers, mesure des traits pointillés (repli sur les proportions du gabarit, avec avertissement). Grille incomplète ⇒ fiche rouge « grille non reconnue », aucune lecture.
4. **Découpage** (`image/decoupage.py`) : capture de chaque case (marge 15 % / 50 %), de la ligne du jour, de l'en-tête et des signatures ; coordonnées sur la page.
5. **Cases vides** (`image/encre.py`) : encre mesurée traits retirés ; une case sans encre est « Vide » sans appel à l'IA. Signatures : présente/absente par mesure d'encre, jamais envoyées à l'IA.
6. **Lecture A** : un appel par bloc (image du bloc, cases repérées L1–L7/TS).
7. **Lecture B** : un appel par bloc, cases isolées, numérotées et mélangées ; la correspondance numéro → case est gardée à part (`correspondances_B.json`).
8. **Normalisation** (`regles/normalisation.py`) : `5h` → 05:00, `6,5` → 6:30, `Repos` étendu à toute la ligne ; tout format inconnu est « invalide » (rouge), jamais corrigé en silence.
9. **Contrôles** (`regles/controles.py`) : C1 lectures différentes, C2 total du jour, C3 total semaine, C4 date/calendrier, C5 valeur invalide ou fin avant début, C6 amplitude, C7 valeur inhabituelle, C8 référentiel. Une alternative déclarée par un lecteur garde le champ orange sauf si un contrôle vérifiable (calendrier, C2, C3) l'écarte.
10. **Score** (`regles/score.py`) : 5 critères pondérés (`config.yaml`).

Lecteurs (`lecture/lecteurs.py`) :
- `LecteurClaude` : API Claude, sortie JSON imposée (structured outputs), réponses mises en cache dans `reponse.json`. Clé uniquement par la variable d'environnement `ANTHROPIC_API_KEY`.
- `LecteurFichiers` : lit des `reponse.json` déposés à la main (tests, lecture humaine, essais sans clé).

## Écran de validation (lot 2)

### Base SQLite (`api/base.py`)

Tables du cahier des charges : `entreprise`, `salarie`, `gabarit`, `document`, `page`, `fiche`,
`ligne_jour`, `champ`, `controle`, `journal`, plus `decision` (historique servant à l'annulation).
Le journal est en ajout seul : des déclencheurs SQLite refusent `UPDATE` et `DELETE`.
`fiches charger` est idempotent (empreinte SHA-256).

### Règles des décisions (`api/service.py`)

- **Valider** : retient la valeur proposée ; refusé si aucune valeur exploitable n'a été lue.
- **Modifier** : saisie normalisée et contrôlée (HH:MM, H:MM pour les totaux, jour 1–31, « Repos », « Vide ») ; saisie invalide ⇒ 422, rien n'est enregistré.
- **Refuser** : commentaire obligatoire ; la valeur devient inconnue ; la fiche ne peut pas être validée.
- Chaque décision : valeur avant, valeur après, auteur, horodatage (table `decision` + `journal`).
- **Annuler** : dépile la dernière décision du champ (ou de la fiche, Ctrl+Z). Une décision ou annulation sur une fiche validée la rouvre (tracé). Fiche exportée : plus rien n'est modifiable.
- **Valider la fiche** : refusé tant qu'une case à vérifier n'a pas de décision ou qu'une case est refusée.

### Import et traitement en tâche de fond (`api/traitements.py`)

Le fichier est enregistré dans `data/imports/<empreinte>/`, puis traité par une file à un seul
travailleur (un document à la fois) ; les 12 appels à l'IA d'une page (6 blocs × lectures A et B) partent
en parallèle (`lecture.paralleles` dans `config.yaml`). L'étape et la progression sont écrites dans la
table `traitement`. Toute réponse de l'IA non conforme arrête le traitement avec un message (rien n'est
deviné) ; les lectures déjà obtenues sont en cache, une réimportation ne les refacture pas. Un traitement
interrompu par l'arrêt du serveur est marqué « erreur » au redémarrage.

### Exports (`api/export.py`)

Bloqués tant que la fiche n'est pas validée et que le salarié n'est pas renseigné. CSV : une ligne par jour,
`;`, UTF-8 avec BOM (Excel FR), heures décimales à virgule. Excel : Synthèse, Heures par jour, Semaines,
Traçabilité (origine de chaque valeur, lectures A/B, décision, auteur, horodatage, lien vers la capture).
L'export fige la fiche (statut Exportée, journal « export »). Structure provisoire : le classeur de
démonstration cité par le cahier des charges n'a pas été fourni.

### Recalcul en direct (`regles/recalcul.py`)

Valeur courante d'un champ = valeur finale (validée/modifiée), sinon inconnue (refusée), sinon
valeur proposée. Recalcule durée de chaque jour, C2, somme et C3 par semaine, total du mois.
Une valeur inconnue rend le jour « non calculable » : aucun total n'est affiché sur une valeur devinée.
Sans décision, le recalcul redonne exactement les totaux du lot 1 (vérifié sur les fiches réelles).

### API (`api/app.py`, préfixe `/api`, documentation interactive `/docs`)

| Méthode | Chemin | Rôle |
| --- | --- | --- |
| GET | `/api/fiches` | Liste (filtres statut, couleur, entreprise, mois), orange d'abord |
| GET | `/api/fiches/{id}` | En-tête, score, avertissements, totaux recalculés |
| GET | `/api/fiches/{id}/champs?filtre=a_verifier\|tous` | Champs dans l'ordre de traitement |
| POST | `/api/champs/{id}/decision` | `{decision, valeur, commentaire}` → champ + totaux recalculés |
| POST | `/api/champs/{id}/annuler` | Annule la dernière décision du champ |
| POST | `/api/fiches/{id}/annuler` | Ctrl+Z : annule la dernière décision de la fiche |
| POST | `/api/fiches/{id}/valider` | Clôt la fiche |
| PUT | `/api/fiches/{id}/salarie` | Saisie / correction du nom du salarié (journalisée) |
| POST | `/api/documents` | Import (multipart : fichiers, mois, entreprise, noms par page) |
| GET | `/api/documents`, `/api/documents/{id}/statut` | Suivi des traitements (étape, progression, fiches créées) |
| GET | `/api/fiches/{id}/export?format=csv\|xlsx` | Export d'une fiche validée (la fige : statut Exportée) |
| GET | `/api/exports?mois=&entreprise=&format=` | Export de toutes les fiches validées d'un mois |
| GET | `/api/config` | Mode de lecture, présence de la clé d'API (jamais sa valeur) |
| GET | `/api/champs/{id}/capture` | Case découpée |
| GET | `/api/champs/{id}/contexte` | Ligne du jour (ou bloc pour un total semaine), case encadrée |
| GET | `/api/lignes/{id}/capture?surligner=` | Ligne du jour, case encadrée |
| GET | `/api/pages/{id}/image?surligner=` | Page entière, case surlignée |

Auteur : en-tête `X-Utilisateur` (encodé en pourcentage), saisi dans l'interface. Pas
d'authentification avant le lot 3.

### Interface (`frontend/src/`)

| Fichier | Rôle |
| --- | --- |
| `App.tsx` | Bandeau, nom de l'opérateur, routage (`#liste`, `#import`, `#fiche-N`) |
| `Import.tsx` | Glisser-déposer, entreprise, mois, noms par page, suivi des traitements (barre de progression) |
| `ListeFiches.tsx` | Liste des fiches, filtres, ↑/↓/Entrée |
| `Validation.tsx` | En-tête, tableau des champs, pied de page des totaux, raccourcis clavier, passage automatique à la case suivante |
| `Popup.tsx` | Case ×3, ligne du jour, valeur et alternative, lectures A/B, motifs, zoom/contraste/luminosité, page entière |
| `Saisie.tsx`, `saisie.ts` | Masque de saisie et contrôle avant envoi |
| `api.ts` | Client de l'API ; bascule sur `demo.ts` dans le build de démonstration |
| `demo.ts` | Port des règles Python dans le navigateur (version de test sans serveur) |

Raccourcis : Espace (pop-up), V, R, M, Entrée (confirmer / suivante), ↑/↓, Ctrl+Z, Échap.

## Sécurité et RGPD (état actuel)

- Seuls les blocs horaires sont envoyés à l'IA ; ni en-tête, ni nom, ni signature.
- Clé d'API par variable d'environnement uniquement.
- `data/` (pages, captures, base) n'est pas versionné ; la fiche réelle de test n'est pas incluse dans l'archive.
- Version de test : données pseudonymisées (noms remplacés, en-tête, signatures et bas de page effacés).
- Non encore traités (lots 3 et 4) : comptes et rôles, HTTPS, chiffrement, purge automatique, cloisonnement par entreprise.
