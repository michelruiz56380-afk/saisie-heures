# Mise en ligne pour les testeurs

1. Serveur (VPS Ubuntu avec Docker), nom de domaine pointé vers son adresse IP.
2. `git clone https://github.com/michelruiz56380-afk/saisie-heures && cd saisie-heures/deploiement`
3. Créer `.env` (droits 600) avec `DOMAINE=…` et `ANTHROPIC_API_KEY=…` : la clé est saisie par son titulaire.
4. `docker compose up -d --build`
5. Créer un compte par testeur (le mot de passe s'affiche une seule fois) :
   `docker compose exec app uv run --no-sync fiches compte ajouter claire --nom "Claire Martin"`
   (`--admin` pour vous ; `fiches compte liste`, `fiches compte desactiver claire`).
   Chaque compte est aussi un contrôleur : on peut lui affecter des fiches.
6. Mise à jour : `git pull && docker compose up -d --build` (la base et les fichiers sont dans le volume `donnees`).

Avant d'y mettre de vraies fiches : contrat de sous-traitance (hébergeur, Anthropic), limite de dépense API,
purge des données après le test (`docker compose down -v` efface tout).
