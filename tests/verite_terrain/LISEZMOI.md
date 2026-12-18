# Vérité terrain

Un CSV par fiche : `<nom du PDF>_pNN.csv`, séparateur `;`, colonnes `id;date;champ;valeur;verifie`.

- `valeur` : ce qui est réellement écrit, sous forme libre (`7h`, `13h30`, `Repos`, vide = case vide).
  Convention : une ligne « Repos » vaut `Repos` dans les 4 cases horaires. `?` = inconnu, non comparé.
- `verifie` : `oui` uniquement quand une personne a contrôlé la valeur sur le papier.

**État actuel : BROUILLON.** Les fichiers `fiche_2026-07_p01.csv` et `fiche_2026-07_p02.csv` ont été
remplis par lecture visuelle de Claude (session de développement), pas par une personne. Tant que la
colonne `verifie` vaut `non`, les résultats de l'évaluation sont provisoires et en partie circulaires
(une IA comparée à une IA). La page 1 contient 4 heures de fin incertaines (11h ou 12h) marquées `?`.

Pour créer un modèle à remplir à la main : `uv run fiches evaluer --modele-csv`.
