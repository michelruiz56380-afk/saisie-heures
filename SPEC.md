# Cahier des charges – Outil de validation des fiches d’heures manuscrites

Dec 18, 2026 · @michel ruiz

## Faisabilité

Le projet est réalisable, à une condition technique : **découper l’image case par case avant de la lire, et non l’inverse.** Le pop-up « capture exacte » en découle naturellement.

**Pourquoi c’est le point clé.** Un modèle d’IA qui lit une page entière rend des valeurs, mais pas leur position précise sur l’image. Demander après coup « où se trouvait ce chiffre ? » donne des coordonnées approximatives, donc des captures parfois décalées. À l’inverse, si l’outil repère d’abord la grille du formulaire (les traits du tableau), il connaît la position exacte de chaque case. Il la découpe, puis fait lire uniquement ce découpage. La capture montrée à l’opérateur est alors **exactement** l’image qui a été lue : aucune divergence possible.

**Ce qui joue en faveur du projet.** Le formulaire « Décompte de la durée de présence » est toujours le même : 6 blocs de 7 lignes, 2 plages horaires, un total journalier et un total hebdomadaire. Une grille connue se détecte de façon fiable avec des outils classiques de traitement d’image, sans IA.

**Limites connues, à traiter dès la conception :**

- **Écritures qui débordent des cases.** Sur la fiche test, « Repos » est écrit à cheval sur deux colonnes. Le pop-up doit donc montrer la case **et** la ligne entière du jour.
- **Confiance de l’IA peu fiable.** Un modèle qui dit « je suis sûr à 90 % » n’est pas calibré. La confiance doit venir de faits vérifiables : deux lectures concordantes et des contrôles arithmétiques réussis.
- **Scans mal cadrés ou photos de smartphone.** La fiche test a la marge gauche coupée. Il faut redresser l’image et ne pas dépendre de la colonne des jours : le calendrier les retrouve à partir de la date.
- **Autres modèles de fiches.** La V1 ne gère que ce formulaire. Chaque nouveau modèle demande une description de sa grille (un fichier de configuration), pas de nouveau code.

**Une réserve sur le besoin exprimé.** Faire valider *chaque* donnée recréerait la charge de saisie : une fiche mensuelle contient environ 31 jours × 6 champs, soit près de 190 décisions. L’outil doit donc **pré-valider** ce qui est lu deux fois de façon identique et cohérent avec les totaux. L’opérateur ne traite que les cases signalées, avec les trois boutons Valider / Refuser / Modifier. Il garde la possibilité de tout revoir s’il le souhaite.

## Objectif et périmètre

L’outil transforme un scan de fiche d’heures manuscrite en données validées, prêtes pour la paie. L’opérateur ne doit jamais avoir à rouvrir le document d’origine.

**Objectifs mesurables (cibles à confirmer sur le jeu de test) :**

- moins de 3 minutes de traitement humain par fiche mensuelle ;
- au moins 70 % des champs pré-validés automatiquement sur une fiche de qualité correcte ;
- zéro erreur dans les données exportées sur le jeu de test, après validation humaine.

**Dans le périmètre de la V1 :**

- import de PDF scannés et de photos (JPG, PNG), une ou plusieurs fiches par fichier ;
- un seul modèle de formulaire : « Décompte de la durée de présence » ;
- lecture, contrôles, écran de validation, export Excel et CSV ;
- historique de chaque décision.

**Hors périmètre de la V1 :** autres modèles de fiches, connexion directe à un logiciel de paie, application mobile, gestion multi-entreprises avancée.

**Utilisateurs :**

| Rôle | Ce qu’il fait |
| --- | --- |
| Opérateur de saisie | Importe les fiches, traite les cases signalées, exporte |
| Superviseur | Tranche les cases refusées, consulte l’historique, valide l’export final |
| Administrateur | Gère les comptes, les modèles de fiches, la liste des salariés et les seuils |

La **liste des salariés** par entreprise est une donnée d’entrée. Elle permet de corriger un nom mal lu, comme « Gréjois / Grégeois » sur la fiche test, par simple choix dans une liste.

## Parcours utilisateur et écrans

Le parcours tient en quatre écrans. L’opérateur passe l’essentiel de son temps sur l’écran de validation, piloté au clavier.

1. **Import.** Glisser-déposer un ou plusieurs fichiers. Choisir l’entreprise et le mois, ou les laisser détecter puis confirmer. Le traitement tourne en arrière-plan, avec une barre de progression par fiche.
2. **Liste des fiches.** Une ligne par fiche : entreprise, salarié, mois, score sur 100, pastille de couleur, nombre de cases à vérifier, statut (À traiter / En cours / Validée / Exportée). Tri par défaut : les fiches orange d’abord, car ce sont elles qui demandent du travail.
3. **Écran de validation d’une fiche.** Voir le détail ci-dessous.
4. **Export.** Disponible uniquement quand toutes les cases ont une décision. Formats Excel (même structure que le classeur de démonstration) et CSV pour la paie.

### Écran de validation

**En-tête :** entreprise, salarié (liste déroulante issue du référentiel), mois, score, compteur « 4 cases à vérifier sur 186 ». Un interrupteur bascule entre « Cases à vérifier seulement » (par défaut) et « Toute la fiche ».

**Corps :** un tableau, une ligne par champ à décider.

| Colonne | Contenu |
| --- | --- |
| Date | jeudi 2 juillet 2026 |
| Champ | Matin – heure de fin |
| Valeur proposée | 12:00, avec la lecture alternative si elle existe (« ou 11:00 ») |
| Pourquoi c’est signalé | Motif en clair : « deux lectures différentes », « total du jour incohérent »… |
| Voir | Bouton œil qui ouvre le pop-up |
| Décision | Trois boutons : Valider, Refuser, Modifier |

**Pied de page :** totaux de la semaine et du mois, **recalculés en direct** à chaque décision. Un total qui redevient cohérent passe au vert sous les yeux de l’opérateur.

### Pop-up de visualisation

Il s’ouvre au clic sur l’œil, ou avec la touche Espace. Il contient, de haut en bas :

1. **La case découpée**, agrandie environ 3 fois, avec un peu de marge autour pour voir les débordements.
2. **La ligne entière du jour**, de la date au total journalier, la case concernée encadrée en couleur.
3. La valeur proposée et l’alternative, en gros caractères.
4. Les trois boutons de décision, avec un champ de saisie qui apparaît sur « Modifier ».
5. Un lien discret « Voir la page entière », qui ouvre la page avec la case surlignée. C’est un recours, pas le chemin normal.

Boutons de zoom et de contraste. Un réglage de luminosité aide beaucoup sur les crayons pâles.

### Raccourcis clavier

| Touche | Action |
| --- | --- |
| Espace | Ouvrir / fermer le pop-up |
| V | Valider |
| R | Refuser |
| M | Modifier (place le curseur dans la saisie) |
| Entrée | Confirmer la saisie et passer à la case suivante |
| Flèches haut / bas | Case précédente / suivante |
| Ctrl + Z | Annuler la dernière décision |

Après chaque décision, le curseur passe automatiquement à la case suivante à vérifier. Le pop-up reste ouvert et affiche la case suivante.

## Règles fonctionnelles

Un champ n’est pré-validé que si deux lectures indépendantes donnent la même valeur et qu’aucun contrôle de sa ligne n’échoue. Tout le reste passe devant un humain.

### Statut d’un champ après lecture

| Statut | Couleur | Condition | Affiché par défaut |
| --- | --- | --- | --- |
| Pré-validé | Vert | 2 lectures identiques, valeur valide, contrôles de la ligne OK | Non |
| À vérifier | Orange | Lectures différentes, ou un contrôle de la ligne échoue | Oui |
| À corriger | Rouge | Lecture impossible, valeur invalide (25:00, fin avant début) ou date incohérente | Oui, en tête de liste |

### Les trois décisions

- **Valider** : la valeur proposée est retenue telle quelle.
- **Modifier** : l’opérateur saisit la bonne valeur. La saisie est contrôlée (masque HH:MM, ou choix « Repos » / « Vide »). L’outil propose l’alternative lue en un clic.
- **Refuser** : l’opérateur ne peut pas trancher, même en voyant la capture. Le champ part chez le superviseur avec un commentaire obligatoire. Le superviseur saisit la valeur ou marque « à demander au salarié ». Une fiche avec un champ refusé ne peut pas être exportée.

Chaque décision enregistre : la valeur avant, la valeur après, l’auteur, la date et l’heure. Une décision peut être annulée tant que la fiche n’est pas exportée.

### Normalisation des valeurs lues

| Écrit sur la fiche | Valeur retenue |
| --- | --- |
| 5h, 5h00, 5:00, 05h | 05:00 |
| 13h30, 13.30, 13:30 | 13:30 |
| Repos, R, repos (même à cheval sur deux cases) | Repos, sur toute la ligne |
| Case vide, tiret | Vide |
| 6h30 dans un total | 6,5 heures |

### Contrôles automatiques

Un contrôle qui échoue fait passer en orange les champs qu’il concerne, avec son motif en clair.

| Code | Contrôle | Champs signalés |
| --- | --- | --- |
| C1 | Les deux lectures diffèrent | Le champ |
| C2 | Durée calculée ≠ total journalier écrit | Toute la ligne du jour |
| C3 | Somme des jours ≠ total hebdomadaire écrit | Les totaux de la semaine |
| C4 | Date absente de la ligne attendue du calendrier | La date (en rouge) |
| C5 | Heure invalide, ou fin antérieure au début | Le champ (en rouge) |
| C6 | Amplitude d’une journée supérieure au seuil réglé par l’administrateur | Toute la ligne du jour |
| C7 | Valeur inhabituelle pour ce salarié (écart avec ses horaires les plus fréquents du mois) | Le champ |
| C8 | Nom du salarié absent du référentiel | L’en-tête |

Les signatures manquantes (salarié ou employeur) sont **signalées comme avertissement de conformité** sur la fiche et dans l’export. Elles ne bloquent pas l’export. Le seuil de C6 est un paramètre : les durées maximales applicables dépendent de la convention collective, à vérifier par le client.

**Cas d’une fiche sans totaux écrits** (comme la fiche 1 du test) : C2 et C3 sont impossibles. La pré-validation reste permise si C1, C5, C6 et C7 passent, mais le score de la fiche est réduit (critère « vérifiabilité »).

### Score de la fiche sur 100

Il reprend la grille de notation déjà définie, calculée automatiquement :

| Critère | Poids | Mesure automatique |
| --- | --- | --- |
| Qualité de l’image | 15 | Netteté, résolution, grille détectée en entier |
| Lisibilité | 25 | Part des champs où les deux lectures concordent |
| Respect des cases | 10 | Part des cases sans encre qui déborde sur les bords |
| Complétude | 20 | Totaux présents, signatures présentes, nom reconnu |
| Vérifiabilité | 30 | Part des lignes recoupées par un total, et part des contrôles C2–C3 réussis |

Seuils : 80 et plus en vert, de 50 à 79 en orange, moins de 50 en rouge. Les poids et seuils sont réglables par l’administrateur. Ils devront être recalibrés sur le jeu de test.

## Architecture technique et circuit de traitement

L’application web comporte trois briques : une interface React, une API Python et un circuit de traitement d’image. Ce circuit appelle l’IA uniquement pour lire des cases déjà découpées.

### Choix techniques (V1)

| Brique | Choix | Raison |
| --- | --- | --- |
| Interface | React + TypeScript + Vite + Tailwind | Écran de validation réactif, raccourcis clavier |
| API | Python 3.12 + FastAPI | Même langage que le traitement d’image |
| Traitement d’image | OpenCV, PyMuPDF (PDF vers images à 300 dpi), Pillow | Outils standards, sans coût de licence |
| Lecture de l’écriture | API Claude (vision), réponses au format JSON imposé | Lit bien l’écriture manuscrite, sortie structurée |
| Tâches de fond | Tâches de fond FastAPI + table des traitements | Suffisant en V1, à remplacer par une file de tâches au-delà de quelques centaines de fiches par jour |
| Base de données | SQLite en V1, PostgreSQL ensuite | Démarrage simple, migration prévue |
| Fichiers | Disque local (dossier data/), stockage objet ensuite | Captures et pages enregistrées en PNG |
| Export | openpyxl (Excel), module csv | Format identique au classeur de démonstration |

Le modèle d’IA est un paramètre de configuration. Les tarifs et conditions d’usage de l’API sont à vérifier au moment du développement. Un service d’OCR spécialisé qui renvoie aussi la position des mots (Azure Document Intelligence, Google Document AI) peut servir de seconde lecture. Il est à comparer sur le jeu de test.

### Circuit de traitement d’une page

1. **Import** : chaque page PDF est convertie en image à 300 dpi. Les photos sont acceptées telles quelles.
2. **Préparation** : passage en niveaux de gris, renforcement du contraste, redressement de l’image d’après l’angle des traits horizontaux. Pour une photo, le contour du formulaire est détecté et la perspective est corrigée.
3. **Détection de la grille** : extraction des traits horizontaux et verticaux, calcul des intersections, puis reconstitution des cases. Le résultat est comparé au gabarit du formulaire (un fichier JSON qui décrit blocs, lignes et colonnes). Si la grille ne correspond pas, la fiche passe en rouge « grille non reconnue », sans lecture automatique.
4. **Découpage** : pour chaque case, l’outil enregistre une capture avec 15 % de marge, la capture de la ligne entière du jour, et les coordonnées de la case sur la page. Les zones d’en-tête (entreprise, salarié, mois) et de signature sont aussi découpées.
5. **Détection des cases vides** : une case sans encre, une fois les traits retirés, est notée vide sans appel à l’IA. Cela réduit le coût et les erreurs.
6. **Lecture A, avec contexte** : un appel par bloc-semaine. L’IA reçoit l’image du bloc et rend un JSON par case (valeur brute, valeur normalisée, lecture alternative, lisible oui/non).
7. **Lecture B, sans contexte** : un appel par bloc-semaine aussi, mais avec les cases envoyées comme images séparées et numérotées, dans le désordre. L’IA ne peut donc pas « deviner » une valeur d’après les lignes voisines. Deux lectures qui concordent dans ces conditions constituent une vraie preuve.
8. **Normalisation, contrôles, statuts et score**, selon les règles fonctionnelles.
9. **Enregistrement** en base. La fiche apparaît dans la liste avec son score.

**Consignes données à l’IA pour les deux lectures :** température à 0. Ne jamais compléter une valeur illisible : répondre « illisible ». Recopier l’écriture telle qu’elle est (valeur brute) avant de la normaliser. Signaler toute lecture alternative plausible, par exemple 1 et 7, 2 et 5, 3 et 5.

**Pourquoi deux lectures différentes plutôt que la même lecture faite deux fois :** relancer le même appel donne souvent la même erreur. Changer le cadrage (bloc entier, puis case isolée) rend les erreurs indépendantes. C’est le même principe que la double saisie en comptabilité.

Le schéma ci-dessous montre comment les briques s’enchaînent.

*Diagram: Seuls les champs incertains passent devant l'opérateur (circuit de traitement · de l'import à l'export)*

Les champs verts vont directement à l’export ; l’opérateur ne voit que les champs orange et rouges, avec leur capture.

## Modèle de données et API

La donnée centrale est le **champ** : une case de la fiche, avec ses deux lectures, ses coordonnées sur l’image, son statut et la décision humaine.

### Tables

| Table | Champs principaux |
| --- | --- |
| entreprise | id, nom |
| salarie | id, entreprise\_id, nom, prénom, actif |
| gabarit | id, nom, version, description\_grille (JSON) |
| document | id, nom\_fichier, empreinte\_sha256, importé\_par, importé\_le, statut\_traitement |
| page | id, document\_id, numéro, chemin\_image, angle\_redressement, qualité\_image |
| fiche | id, page\_id, gabarit\_id, entreprise\_id, salarie\_id, mois, score, couleur, statut (à traiter, en cours, validée, exportée) |
| ligne\_jour | id, fiche\_id, date, bloc\_semaine, chemin\_capture\_ligne |
| champ | id, fiche\_id, ligne\_jour\_id (nul pour l’en-tête), type, position\_x, position\_y, largeur, hauteur, chemin\_capture, lecture\_a\_brute, lecture\_a, lecture\_b, alternative, statut\_auto, motifs (liste de codes C1 à C8), décision, valeur\_finale, décidé\_par, décidé\_le, commentaire |
| controle | id, fiche\_id, code, portée (champ, jour ou semaine), résultat, détail |
| journal | id, utilisateur, action, objet, valeur\_avant, valeur\_après, horodatage |

Types de champ : matin\_début, matin\_fin, aprem\_début, aprem\_fin, total\_jour, total\_semaine, date, entreprise, salarié, mois, signature\_salarié, signature\_employeur.

L’empreinte SHA-256 du fichier empêche d’importer deux fois le même scan. Le journal n’est jamais modifié ni supprimé, seulement complété.

### Points d’accès de l’API

| Méthode | Chemin | Rôle |
| --- | --- | --- |
| POST | /documents | Importer un ou plusieurs fichiers, lancer le traitement |
| GET | /documents/{id}/statut | Suivre l’avancement du traitement |
| GET | /fiches | Lister les fiches, avec filtres par statut, couleur, entreprise et mois |
| GET | /fiches/{id} | En-tête, totaux, contrôles et score |
| GET | /fiches/{id}/champs?filtre=a\_verifier | Champs à décider, dans l’ordre de traitement |
| GET | /champs/{id}/capture | Image PNG de la case |
| GET | /lignes/{id}/capture | Image PNG de la ligne entière, case concernée encadrée |
| GET | /pages/{id}/image?surligner={champ\_id} | Page entière, case surlignée |
| POST | /champs/{id}/decision | Corps : {decision: valider, refuser ou modifier, valeur, commentaire}. Réponse : nouveaux totaux et contrôles recalculés |
| POST | /champs/{id}/annuler | Annuler la dernière décision |
| POST | /fiches/{id}/valider | Clore la fiche, refusé s’il reste un champ sans décision |
| GET | /fiches/{id}/export?format=xlsx ou csv | Exporter une fiche |
| GET | /exports?mois=2026-07&entreprise={id} | Exporter toutes les fiches validées d’un mois |

La réponse de POST /champs/{id}/decision renvoie directement les totaux recalculés. L’interface met ainsi à jour le pied de page sans second appel.

## Sécurité, RGPD et traçabilité

Les fiches contiennent des données personnelles de salariés : nom, horaires, signature. L’outil doit donc limiter ce qu’il envoie à l’IA, conserver le moins longtemps possible et tracer chaque décision.

**Minimisation des données envoyées à l’IA.** Les lectures A et B ne portent que sur les blocs horaires, sans en-tête ni signature. Le nom du salarié est retrouvé par rapprochement avec le référentiel, et confirmé par l’opérateur. Les captures de signature ne servent qu’à détecter « présente ou absente », par simple mesure de l’encre, sans appel à l’IA.

**Contrats.** Si l’outil traite les fiches pour le compte d’un client, il faut un contrat de sous-traitance avec ce client (article 28 du RGPD). Le fournisseur de l’API d’IA est un sous-traitant ultérieur. Il faut vérifier dans ses conditions contractuelles : le lieu de traitement, la durée de conservation des données envoyées, et l’absence d’utilisation pour l’entraînement des modèles.

**Conservation.** Durée réglable par l’administrateur. Les images (pages et captures) sont supprimées automatiquement après un délai suivant l’export. Les données validées et le journal sont conservés selon la durée définie avec le client.

**Accès.** Connexion par identifiant et mot de passe, avec rôles (opérateur, superviseur, administrateur). HTTPS obligatoire. Fichiers et base chiffrés sur le disque. Chaque entreprise ne voit que ses propres fiches.

**Traçabilité.** Chaque décision est enregistrée dans le journal : qui, quand, valeur avant, valeur après. L’export peut inclure une colonne « origine de la valeur » (lu automatiquement, validé, modifié). En cas de contrôle ou de litige sur les heures, on peut ainsi remonter de chaque chiffre exporté à la capture d’origine.

**AI Act, point à analyser.** L’outil lit des documents pour préparer la paie : il ne prend aucune décision sur les salariés et ne les évalue pas. Une analyse de sa qualification au regard de l’AI Act reste à faire avant la mise en production, notamment si des usages de suivi du personnel venaient s’y ajouter.

## Jeu de test, lots et critères d’acceptation

Avant l’interface, il faut constituer un jeu de test et mesurer la lecture. Sans cela, impossible de savoir si l’outil fait gagner du temps ou s’il déplace les erreurs.

### Jeu de test (à réunir avant le développement)

- Environ 30 fiches réelles, anonymisées si besoin, choisies pour couvrir la diversité : écritures soignées et difficiles, stylo et crayon, scans et photos de smartphone, fiches avec et sans totaux.
- Pour chacune, la **vérité terrain** : les valeurs exactes saisies par une personne, dans un fichier CSV au même format que l’export.
- La fiche de juillet 2026 déjà analysée en fait partie (deux pages, deux profils opposés : 53 et 86 sur 100).

### Lots de développement

1. **Lot 1 – Circuit de traitement en ligne de commande.** Import, redressement, détection de grille, découpage, lectures A et B, contrôles, score. Sortie : un JSON par fiche et un dossier de captures. Un script compare le résultat à la vérité terrain. Ce lot décide de la suite : si la lecture n’atteint pas les cibles, on ajuste avant de construire l’interface.
2. **Lot 2 – Écran de validation.** Liste des fiches, écran de validation, pop-up, trois décisions, raccourcis clavier, recalcul en direct.
3. **Lot 3 – Exports, journal et rôles.** Excel et CSV, journal des décisions, comptes, circuit de refus vers le superviseur, référentiel des salariés.
4. **Lot 4 – Mise en production.** Hébergement, HTTPS, chiffrement, sauvegardes, purge automatique, test avec 2 ou 3 opérateurs réels.

### Critères d’acceptation

- [ ] La grille est détectée sur au moins 95 % des pages du jeu de test. Les échecs sont tous signalés en rouge, jamais lus à tort.
- [ ] Aucun champ pré-validé (vert) n’est faux sur le jeu de test. C’est le critère le plus important : une erreur en vert ne serait vue par personne.
- [ ] Au moins 70 % des champs sont pré-validés sur les fiches de qualité correcte (cible à ajuster après le lot 1).
- [ ] Chaque capture affichée montre bien la case annoncée (contrôle visuel sur 100 champs tirés au hasard).
- [ ] Une fiche orange se traite en moins de 3 minutes par un opérateur formé, sans ouvrir le document d’origine.
- [ ] Les totaux recalculés s’affichent en moins d’une seconde après chaque décision.
- [ ] L’export est bloqué tant qu’un champ reste sans décision ou refusé.
- [ ] Chaque valeur exportée peut être reliée à sa capture et à sa décision dans le journal.

**Indicateur à suivre en production :** le taux de champs « modifiés » par les opérateurs. S’il monte, la lecture se dégrade : nouveau type de fiche, scanner déréglé, nouvel auteur. Ces modifications constituent aussi un futur jeu de test, gratuit, pour améliorer l’outil.

## Prompt de démarrage pour Claude Code

Pour démarrer : exporter ce cahier des charges en Markdown et le placer à la racine du projet sous le nom SPEC.md. Mettre le PDF de juillet 2026 dans tests/fixtures/. Puis coller le prompt ci-dessous. Il limite volontairement la première session au lot 1.

```markdown
Lis SPEC.md en entier. Nous construisons l'outil décrit, lot par lot.

Commence UNIQUEMENT par le lot 1 (circuit de traitement en ligne de commande), en Python 3.12.

1. Propose d'abord l'arborescence du projet et le fichier gabarit JSON du formulaire
   "Décompte de la durée de présence" (6 blocs de 7 lignes ; colonnes Date, Matin début,
   Matin fin, Après-midi début, Après-midi fin, Total journalier ; total semaine par bloc ;
   en-tête entreprise, salarié, mois ; signatures). Attends ma validation.
2. Implémente la détection de grille et le découpage sur tests/fixtures/*.pdf.
   Génère une image de contrôle avec les cases détectées encadrées et numérotées,
   pour que je vérifie visuellement. Pas d'appel à l'IA à cette étape.
3. Ensuite seulement : lectures A et B via l'API Claude (clé dans la variable
   d'environnement ANTHROPIC_API_KEY, modèle paramétrable dans config.yaml),
   sorties JSON validées par un schéma, puis normalisation, contrôles C1 à C8 et score.
4. Écris un script d'évaluation qui compare la sortie à tests/verite_terrain/*.csv
   et affiche : taux de grilles détectées, champs verts faux, part de champs verts,
   et la liste des erreurs avec le chemin de leur capture.

Règles : tests automatisés (pytest) pour la normalisation et les contrôles ;
aucune valeur devinée ; toute incertitude remonte en statut orange ou rouge.
Ne passe pas au lot 2 sans mon accord.
```

Pour la fiche de juillet, la vérité terrain peut partir du classeur Excel déjà produit, après vérification humaine des 4 cases incertaines de la fiche 1 et du nom du salarié.
