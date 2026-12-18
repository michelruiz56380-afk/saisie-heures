# Fiches d'heures – lot 1 (circuit en ligne de commande) et lot 2 (écran de validation)

Outil de validation des fiches d'heures manuscrites : l'IA lit les cases découpées deux fois,
de façon indépendante ; seuls les champs incertains passent devant un opérateur.

Documentation :

- `SPEC.md` : cahier des charges ;
- `docs/ARCHITECTURE.md` : fonctionnement, arborescence, base, API, interface ;
- `docs/ETAT_DU_PROJET.md` : avancement, résultats mesurés, décisions prises, points ouverts ;
- **`docs/GUIDE_TEST_REEL.md` : installation sur votre ordinateur et parcours complet import → export.**

Gabarit du formulaire : `gabarits/decompte_presence_v1.json`. Paramètres : `config.yaml`.

## Démarrage rapide

Prérequis : [uv](https://docs.astral.sh/uv/) (installe Python 3.12). Node 22 seulement pour modifier l'interface : elle est fournie compilée (`frontend/dist`).

```bash
uv sync                                         # dépendances Python (dont pytest)
uv run pytest                                   # tests
uv run fiches serveur                           # http://127.0.0.1:8000 : import, validation, export
                                                # (ANTHROPIC_API_KEY requise pour la lecture par l'IA)
```

Sans uv : `python3.12 -m venv .venv && .venv/bin/pip install -e . pytest httpx`.

**Fiche réelle de test non fournie** (données personnelles de salariés). Pour rejouer les tests
sur une fiche réelle, déposez-la dans `tests/fixtures/fiche_2026-07.pdf` ; sinon
`tests/test_fiche_reelle.py` est simplement ignoré.

## Installation

```bash
uv sync
```

## Étape 2 – grille, découpage, image de contrôle (sans IA)

```bash
uv run fiches grille tests/fixtures/*.pdf --mois 2026-07
```

Options : `--entreprise "SARL ..."`, `--salarie 1="Nom Prénom"` (une fois par page).

Sorties dans `data/sorties/<empreinte>_<fichier>/` :

- `document.json` : empreinte SHA-256, statut de chaque page ;
- `page_NN/controle_grille.png` : cases détectées, encadrées et numérotées, à vérifier à l'œil ;
- `page_NN/grille.json` : coordonnées de chaque case, date attendue, mesure d'encre ;
- `page_NN/captures/{cases,lignes,entete,signatures}/` : les images qui seront montrées et lues.

Identifiant d'une case : `b2l4.matin_fin` = bloc 2, ligne 4, colonne Matin H. fin.

## Étape 3 – lectures A et B, contrôles C1 à C8, score

```bash
uv run fiches traiter tests/fixtures/*.pdf --mois 2026-07 --entreprise "SARL ..." \
    --salarie 1="Nom Prénom" --salarie 2="Nom Prénom" --lecteur api
```

- `--lecteur api` : API Claude (clé `ANTHROPIC_API_KEY`, modèle et effort dans `config.yaml`).
  Les réponses sont enregistrées : relancer ne refacture pas les lectures déjà faites.
- `--lecteur fichiers` : sans API. L'outil prépare les demandes dans `page_NN/lectures/{A,B}/bN/`
  (images + `demande.json` avec la consigne exacte) et attend un `reponse.json` par dossier.
  Sert aux tests et à la lecture humaine. Le lien numéro -> case de la lecture B est gardé à part
  (`lectures/correspondances_B.json`) : le lecteur B ne doit pas l'ouvrir.

Sortie : `page_NN/fiche.json` (score, statut et motifs de chaque champ, deux lectures, alternative,
position, capture, totaux, contrôles), validé par `schemas/fiche_sortie.schema.json`.

## Étape 4 – évaluation

```bash
uv run fiches evaluer                 # compare à tests/verite_terrain/*.csv
uv run fiches evaluer --modele-csv    # modèle de CSV à remplir à la main
```

## Tests

```bash
uv run pytest
```

## Lot 2 – écran de validation

Prérequis : Node 22 (interface React + TypeScript + Vite + Tailwind), dépendances Python installées (`uv sync`).

```bash
uv run fiches charger data/sorties          # charge les fiche.json dans data/fiches.db (une fois par document)
uv run fiches serveur                       # http://127.0.0.1:8000
```

- `fiches charger` est idempotent : un document déjà en base (même empreinte SHA-256) est ignoré.
- API sous `/api` (`/api/fiches`, `/api/fiches/{id}/champs?filtre=a_verifier|tous`, `/api/champs/{id}/decision`,
  `/api/champs/{id}/annuler`, `/api/fiches/{id}/annuler` (Ctrl+Z), `/api/fiches/{id}/valider`, images :
  `/api/champs/{id}/capture`, `/api/champs/{id}/contexte`, `/api/lignes/{id}/capture?surligner=`,
  `/api/pages/{id}/image?surligner=`). Documentation interactive : `/docs`.
- Auteur des décisions : nom saisi dans le bandeau « Opérateur » (en-tête `X-Utilisateur`). Comptes et rôles : lot 3.
- Développement de l'interface : `uv run fiches serveur` puis `cd frontend && npm run dev` (proxy `/api`).

Tests :

```bash
uv run pytest                                # dont tests/test_api.py et tests/test_recalcul.py
cd frontend && npm run e2e                   # parcours clavier Playwright (serveur sur le port 8765, voir l'en-tête du script)
```

### Version de test en ligne (sans serveur)

```bash
cd frontend && npm run build:demo && cd ..
uv run fiches demo --base data/fiches.db --sortie frontend/dist-demo   # base fraîchement chargée, sans décision
```

`dist-demo/` est une page statique : les règles (saisie, recalcul C2/C3, décisions, annulation, clôture) sont
simulées dans le navigateur (`frontend/src/demo.ts`, port des règles Python). Données pseudonymisées par défaut :
noms remplacés, en-tête, signatures et bas de page effacés des images. Les décisions restent dans le navigateur
du testeur (bouton « Réinitialiser la démo »). Le même parcours Playwright passe sur les deux versions.

## Import et exports (depuis l'interface)

- `POST /api/documents` (fichiers + mois + entreprise + noms par page) : enregistrement dans `data/imports/`,
  traitement en tâche de fond, suivi par `GET /api/documents/{id}/statut` (étape, progression).
- `uv run fiches serveur --lecteur fichiers` : rejoue des lectures déjà enregistrées (tests, sans IA).
- `GET /api/fiches/{id}/export?format=csv|xlsx`, `GET /api/exports?mois=AAAA-MM&format=csv|xlsx` :
  fiches validées seulement ; une fiche exportée est figée (journal « export »).
- `PUT /api/fiches/{id}/salarie` : saisie ou correction du nom (journal « salarie »).
- Parcours navigateur complet : `cd frontend && PDF=/chemin/fiche.pdf node e2e/parcours_reel.cjs`
  (serveur lancé sur le port 8767 avec `--lecteur fichiers` ou `api`).

## Contrôleurs et version en ligne

- Contrôleurs : liste gérée depuis l'écran « Liste » (bouton « Contrôleurs »), choix du contrôleur à l'import
  (toutes les fiches du document lui sont affectées), réaffectation fiche par fiche, filtre par contrôleur.
  Chaque affectation est tracée au journal (« affectation »). API : `/api/controleurs`, `PUT /api/fiches/{id}/controleur`.
- Version en ligne (testeurs) : `deploiement/LISEZMOI.md` (Docker + Caddy HTTPS). Avec `--authentification`
  (ou `FICHES_AUTHENTIFICATION=1`), chaque requête exige un compte ; un compte = un contrôleur, et les décisions
  sont signées du nom du compte. Comptes : `fiches compte ajouter|liste|desactiver`.
