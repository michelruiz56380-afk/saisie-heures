export type Couleur = "vert" | "orange" | "rouge";
export type DecisionType = "valider" | "modifier" | "refuser";

export interface FicheResume {
  id: number; entreprise: string | null; salarie: string | null; mois: string; score: number | null;
  couleur: Couleur; statut: "a_traiter" | "en_cours" | "validee" | "exportee"; statut_libelle: string;
  statut_traitement: string; motif: string | null; document: string; page: number; page_id: number;
  nb_champs: number; nb_a_verifier: number; nb_restants: number; nb_refuses: number;
  controleur_id: number | null; controleur: string | null;
}

export interface LigneTotal {
  bloc: number; ligne: number; date: string | null; duree_minutes: number | null;
  total_ecrit_minutes: number | null; c2: "ok" | "echec" | "non_evaluable" | "inconnu"; probleme: string | null;
}
export interface SemaineTotal {
  bloc: number; duree_calculee_minutes: number | null; total_ecrit_minutes: number | null;
  c3: "ok" | "echec" | "non_evaluable"; jours_non_calculables: number;
  duree_calculee: string | null; total_ecrit: string | null;
}
export interface Totaux {
  lignes: LigneTotal[]; semaines: SemaineTotal[]; mois_minutes: number | null; mois: string | null;
  jours_non_calculables: number;
}

export interface FicheDetail extends FicheResume {
  score_detail: Record<string, number> | null;
  entete: { salarie: string | null; c8: string | null; motif: string | null } | null;
  avertissements_conformite: string[]; totaux: Totaux;
  valide_par: string | null; valide_le: string | null;
}

export interface Motif { code: string; texte: string; detail: string | null }
export interface Lecture { brut: string | null; alternative: string | null; lisible: boolean }

export interface Champ {
  id: number; code: string; type: string; libelle: string; bloc: number; ligne: number | null;
  ligne_jour_id: number | null; date: string | null; libelle_date: string | null;
  statut_auto: Couleur; motifs: Motif[]; pourquoi: string;
  valeur_proposee: string | null; etat_valeur: string | null; alternative: string | null;
  alternatives_ecartees: { alternative: string; raison: string }[];
  lecture_a: Lecture; lecture_b: Lecture; source: string;
  position: { x: number; y: number; largeur: number; hauteur: number };
  decision: DecisionType | null; valeur_finale: string | null; valeur_courante: string | null;
  decide_par: string | null; decide_le: string | null; commentaire: string | null; validable: boolean;
}

export interface ReponseDecision {
  champ: Champ; totaux: Totaux;
  fiche: { id: number; statut: FicheResume["statut"]; statut_libelle: string; nb_a_verifier: number;
           nb_restants: number; nb_refuses: number };
  derniere_decision: { champ_id: number } | null;
}

export interface Traitement {
  id?: number; fichier: string; statut: "en_attente" | "en_cours" | "termine" | "erreur" | "refuse";
  etape?: string | null; progression?: number; message?: string | null; fiches?: number[];
  entreprise?: string | null; mois?: string; cree_le?: string; controleur?: string | null;
}
export interface ConfigServeur { lecteur: "api" | "fichiers"; cle_api: boolean; modele: string }
export interface Controleur { id: number; nom: string; actif: boolean; nb_fiches_ouvertes: number }
