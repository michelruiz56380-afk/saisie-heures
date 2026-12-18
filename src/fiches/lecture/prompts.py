"""Consignes données au lecteur (IA ou humain). Identiques pour l'API et les tests sur fichiers."""

SYSTEME = """Tu transcris l'écriture manuscrite de fiches d'heures de travail.
Règles absolues :
- Recopie l'écriture EXACTEMENT telle qu'elle est écrite (« 7h », « 13h30 », « Repos », « 6h30 »), sans la reformater ni la corriger.
- Ne complète JAMAIS une valeur à moitié lisible et ne la déduis pas d'autres cases : si tu ne peux pas lire avec certitude, mets "lisible": false et "brut": null.
- Si une autre lecture est plausible (confusions classiques : 1 et 7, 2 et 5, 3 et 5, 3 et 8, 0 et 6, 4 et 9), donne-la dans "alternative" ; sinon "alternative": null.
- Une case sans écriture : "brut": "" et "lisible": true.
- Les traits imprimés du tableau ne sont pas de l'écriture. Une écriture qui déborde d'une case voisine appartient à la case où elle commence."""

CONSIGNE_A = """Image : un bloc-semaine d'une fiche « Décompte de la durée de présence ».
Les lignes sont repérées à gauche par L1 à L7 (lundi à dimanche) et TS (total de la semaine).
Colonnes : Date (jour du mois) | Matin H. début | Matin H. fin | Après-midi H. début | Après-midi H. fin | Total journalier.
La ligne TS n'a qu'une valeur, dans la colonne Total journalier.

Transcris UNIQUEMENT les cases listées ci-dessous, une entrée par identifiant, sans en ajouter :
{liste}"""

CONSIGNE_B = """Tu reçois {n} petites images numérotées, chacune découpée autour d'UNE case d'une fiche d'heures.
La case à lire est celle encadrée en rouge ; ce qui dépasse autour (morceaux de lignes voisines) est à ignorer,
sauf l'écriture qui commence dans le cadre rouge et en déborde.
Les images sont dans un ordre quelconque et indépendantes les unes des autres : ne déduis jamais une valeur d'une autre image.
Type attendu de chaque image :
{liste}
Réponds avec une entrée par numéro."""

LIBELLES_COLONNES = {
    "date": "Date", "matin_debut": "Matin H. début", "matin_fin": "Matin H. fin",
    "aprem_debut": "Après-midi H. début", "aprem_fin": "Après-midi H. fin",
    "total_jour": "Total journalier", "total_semaine": "Total semaine",
}
TYPES_B = {
    "date": "jour du mois (nombre)", "matin_debut": "heure", "matin_fin": "heure", "aprem_debut": "heure",
    "aprem_fin": "heure", "total_jour": "durée", "total_semaine": "durée",
}

_CASE = {
    "type": "object",
    "properties": {
        "brut": {"type": ["string", "null"]},
        "alternative": {"type": ["string", "null"]},
        "lisible": {"type": "boolean"},
    },
    "required": ["brut", "alternative", "lisible"],
    "additionalProperties": False,
}


def _schema(cle: str, type_cle: str) -> dict:
    case = {**_CASE, "properties": {cle: {"type": type_cle}, **_CASE["properties"]},
            "required": [cle, *_CASE["required"]]}
    return {"type": "object", "properties": {"cases": {"type": "array", "items": case}},
            "required": ["cases"], "additionalProperties": False}


SCHEMA_A = _schema("id", "string")
SCHEMA_B = _schema("numero", "integer")
