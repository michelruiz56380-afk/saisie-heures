# État du projet – décembre 2026

## Lots

| Lot | Contenu | État |
| --- | --- | --- |
| 1 | Circuit en ligne de commande, lectures A/B, contrôles, score, évaluation | Fait. Testé sans clé d'API (lectures A et B déposées en fichiers). **Reste : test réel avec l'API Claude.** |
| 2 | Liste, écran de validation, pop-up, 3 décisions, raccourcis, recalcul en direct | Fait. 153 tests pytest + parcours clavier Playwright (20 vérifications) sur le serveur et sur la version de test. |
| 3 | Exports Excel/CSV, journal consultable, comptes et rôles, circuit superviseur, référentiel salariés | **Partiel** : exports CSV/Excel et saisie du nom du salarié faits (pour le test réel). Reste : journal consultable, comptes et rôles, superviseur, référentiel. |
| — | Écran d'import (parcours du cahier des charges, hors lots) | Fait : glisser-déposer, file de traitement, barre de progression. Détection automatique entreprise/mois non faite (choisis par l'opérateur). |
| 4 | Hébergement, HTTPS, chiffrement, sauvegardes, purge, test avec opérateurs réels | Non commencé. |

## Résultats mesurés (fiche réelle de juillet 2026, 2 pages)

- Grille détectée : 2/2 pages, 6/6 blocs, 186 cases actives par page.
- Page 1 : score 44 (rouge), 41 cases à vérifier sur 191. Page 2 : score 91 (vert), 2 cases à vérifier sur 191.
- Évaluation : 0 champ vert faux sur 378 comparés, 89,7 % de champs verts.
- **Réserve majeure** : la vérité terrain (`tests/verite_terrain/*.csv`, colonne `verifie=non`) est un
  brouillon à faire vérifier par un humain ; les lectures ont été faites hors API. Ces chiffres sont
  provisoires et portent sur une seule fiche.
- Recalcul après décision : 28 à 42 ms mesurés (cible < 1 s).
- Parcours complet dans le navigateur avec le vrai PDF (import → traitement → validation → exports) : réussi,
  en rejouant les lectures déjà enregistrées. **Le test avec l'API Claude reste à faire sur votre ordinateur**
  (`docs/GUIDE_TEST_REEL.md`) : la clé ne peut pas être utilisée dans l'environnement de développement.

## Décisions prises en cours de route (à confirmer)

1. « Valider » est impossible sur une case où rien n'a été lu (Modifier ou Refuser seulement).
2. Une valeur refusée ou illisible rend le jour non calculable ; aucun total n'est affiché sur une valeur supposée.
3. Une décision sur une fiche validée la rouvre (tant qu'elle n'est pas exportée), tracé au journal.
4. API sous `/api` ; deux points d'accès ajoutés (Ctrl+Z au niveau de la fiche, contexte d'un total de semaine).
5. Lecture alternative déclarée par l'IA ⇒ champ orange, sauf si calendrier, C2 ou C3 l'écarte.
6. « Température 0 » du cahier des charges : impossible, le paramètre est refusé par les modèles actuels ; la reproductibilité repose sur la mise en cache des réponses.

## Points ouverts

- Faire vérifier la vérité terrain par un humain, puis relancer `fiches evaluer`.
- Test avec une vraie clé d'API (coût, temps, taux de concordance A/B) ; vérifier tarifs et conditions contractuelles (lieu de traitement, conservation, non-entraînement) avant d'envoyer des fiches réelles.
- Recalibrer score et seuils sur un jeu de test plus large (la SPEC demande un jeu de test réuni avant développement).
- Cases « Repos » débordantes lues vides par A et illisibles par B : restent rouges, à recalibrer.
- Ergonomie : envisager « valider toute la ligne » quand le total du jour devient cohérent (écart à la SPEC, à décider).
- L'auteur des décisions est déclaratif tant que les comptes (lot 3) n'existent pas.
- Qualification AI Act à analyser avant la mise en production.
