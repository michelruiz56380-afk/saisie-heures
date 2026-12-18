# Guide – test en conditions réelles sur votre ordinateur

Parcours complet : import du PDF → lecture par l'IA (API Claude) → validation humaine → export CSV et Excel.
Durée d'installation : 10 à 15 minutes la première fois. Fonctionne sous Windows 10/11, macOS et Linux.

## 0. Avant d'envoyer de vraies fiches (RGPD) – à cocher

- [ ] Le client (ou votre entreprise) vous autorise à traiter ces fiches ; contrat de sous-traitance (art. 28) si vous traitez pour un client.
- [ ] Conditions de l'API vérifiées dans votre compte Anthropic : lieu de traitement, durée de conservation des données envoyées, absence d'utilisation pour l'entraînement.
- [ ] Limite de dépense posée dans la console Anthropic (Billing / Limits).

Ce qui part vers l'IA : uniquement les images des blocs horaires et des cases (dates et heures manuscrites).
Jamais l'en-tête, le nom du salarié ni les signatures. Tout le reste (PDF, images, base) reste sur votre ordinateur,
dans le dossier `data/`.

## 1. Installer l'outil « uv » (une seule fois)

uv installe tout seul la bonne version de Python et les dépendances. Node n'est pas nécessaire :
l'interface est déjà compilée dans l'archive (`frontend/dist`).

**Windows** – ouvrir « PowerShell » et coller :

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

**macOS / Linux** – ouvrir le « Terminal » et coller :

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Fermez puis rouvrez la fenêtre (PowerShell ou Terminal) pour que la commande `uv` soit reconnue.

## 2. Décompresser l'archive et installer

1. Décompressez `fiches-heures_v0.3.0.zip`, par exemple dans `Documents`.
2. Dans PowerShell / Terminal, placez-vous dans le dossier :

```bash
cd ~/Documents/fiches-heures
```

   (Windows : `cd $HOME\Documents\fiches-heures`)

3. Installez (2 à 5 minutes, télécharge Python 3.12 et les bibliothèques) :

```bash
uv sync
```

## 3. Créer et donner la clé de l'API Claude

1. Sur https://console.anthropic.com : *Settings → API keys → Create key*. Copiez la clé (elle commence par `sk-ant-`).
2. Donnez-la au programme **pour cette fenêtre seulement** (elle n'est écrite dans aucun fichier) :

**Windows (PowerShell)** :

```powershell
$env:ANTHROPIC_API_KEY = "sk-ant-...votre clé..."
```

**macOS / Linux** :

```bash
export ANTHROPIC_API_KEY="sk-ant-...votre clé..."
```

Ne collez jamais la clé dans un fichier de l'archive, un courriel ou une conversation.

## 4. Lancer l'application

```bash
uv run fiches serveur
```

Ouvrez **http://127.0.0.1:8000** dans votre navigateur. La fenêtre PowerShell / Terminal doit rester ouverte
(c'est le serveur). Pour arrêter : `Ctrl + C` dans cette fenêtre.

L'application n'est accessible que depuis votre ordinateur (adresse 127.0.0.1) : rien n'est exposé sur le réseau.

## 5. Le parcours

1. **Opérateur** (en haut à droite) : saisissez votre nom ; il signe chaque décision dans le journal.
2. **Importer** : entreprise, mois des fiches, noms des salariés (un par ligne, dans l'ordre des pages),
   puis glissez le PDF et cliquez « Lancer le traitement ». Une barre de progression suit chaque étape :
   redressement, détection de la grille, lectures A et B (12 appels à l'IA par page : 6 blocs × 2 lectures).
   Comptez de l'ordre de quelques minutes par page selon le modèle et l'effort réglés dans `config.yaml` (à mesurer).
3. **Ouvrir la fiche** : seules les cases incertaines (orange, rouge) sont listées.
   - `Espace` ouvre la case agrandie et la ligne du jour ; `V` valider, `M` modifier (saisie HH:MM, Repos, Vide),
     `R` refuser (commentaire obligatoire), `↑ ↓` naviguer, `Ctrl + Z` annuler.
   - Le pied de page recalcule les totaux à chaque décision.
4. **Valider la fiche** : possible quand toutes les cases ont une décision et qu'aucune n'est refusée.
5. **Exporter** : boutons « Exporter CSV » / « Exporter Excel » sur la fiche, ou « Export du mois » dans la liste
   (toutes les fiches validées du mois). Une fiche exportée est figée.

Fichiers exportés :

- **CSV (paie)** : une ligne par jour (horaires, durée H:MM et décimale, total écrit, statut du jour, origine des valeurs).
  Séparateur `;`, s'ouvre directement dans Excel.
- **Excel** : feuilles *Synthèse* (total du mois, avertissements de conformité), *Heures par jour*, *Semaines*
  (cohérence des totaux hebdomadaires), *Traçabilité* (chaque case : valeur exportée, lue automatiquement /
  validée / modifiée, lectures A et B, auteur, horodatage).

## 6. Si quelque chose ne va pas

| Message | Cause probable | Que faire |
| --- | --- | --- |
| « clé ANTHROPIC_API_KEY absente » | Clé non définie dans la fenêtre qui a lancé le serveur | `Ctrl + C`, étape 3, puis relancer `uv run fiches serveur` |
| « réponse de lecture rejetée » | Réponse de l'IA non conforme (jamais « réparée ») | Réimporter le même fichier : les lectures déjà faites sont réutilisées, pas refacturées |
| Erreur 429 / « rate limit » | Trop d'appels simultanés pour votre niveau de compte | Dans `config.yaml`, baisser `paralleles: 4` à `2`, relancer |
| « grille non reconnue » | Page mal cadrée, floue, ou autre formulaire | Rescanner à plat (300 dpi) ; ces pages restent en rouge, sans lecture |
| « déjà été importé » | Même fichier (même empreinte) | Normal : la fiche est déjà dans la liste |

Repartir de zéro : arrêter le serveur et supprimer le dossier `data/` (base, PDF importés, captures).

## 7. Ce que ce test ne couvre pas encore

- Pas de comptes ni de rôles (le nom d'opérateur est déclaratif), pas de circuit superviseur pour les refus (lot 3).
- Structure Excel provisoire : le « classeur de démonstration » cité dans le cahier des charges n'a pas été fourni.
- Le nom du salarié est saisi à la main (référentiel des salariés : lot 3).
- Pas de suppression automatique des images après export (lot 4) : pensez à vider `data/` après vos tests.
