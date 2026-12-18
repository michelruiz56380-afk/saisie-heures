import type { Champ, ConfigServeur, Controleur, FicheDetail, FicheResume, ReponseDecision, DecisionType, Traitement } from "./types";
import { demo, imageDemo, Refus } from "./demo";

/** Build de démonstration (VITE_DEMO=1) : API simulée dans le navigateur, aucune donnée envoyée. */
export const DEMO = import.meta.env.VITE_DEMO === "1";

export const utilisateur = {
  lire: () => localStorage.getItem("utilisateur") ?? "",
  ecrire: (nom: string) => localStorage.setItem("utilisateur", nom),
};

export class ErreurApi extends Error {}

async function appel<T>(chemin: string, options: RequestInit = {}): Promise<T> {
  const r = await fetch(`/api${chemin}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      // En-tête HTTP = ASCII seulement : le nom (« Hélène ») est encodé en pourcentage.
      "X-Utilisateur": encodeURIComponent(utilisateur.lire()),
      ...(options.headers ?? {}),
    },
  });
  if (!r.ok) {
    let msg = `${r.status} ${r.statusText}`;
    try { const j = await r.json(); if (j.detail) msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail); } catch { /* */ }
    throw new ErreurApi(msg);
  }
  return r.json() as Promise<T>;
}

const serveur = {
  fiches: () => appel<FicheResume[]>("/fiches"),
  fiche: (id: number) => appel<FicheDetail>(`/fiches/${id}`),
  champs: (id: number, filtre: "a_verifier" | "tous") => appel<Champ[]>(`/fiches/${id}/champs?filtre=${filtre}`),
  decider: (champId: number, decision: DecisionType, valeur?: string, commentaire?: string) =>
    appel<ReponseDecision>(`/champs/${champId}/decision`, {
      method: "POST", body: JSON.stringify({ decision, valeur, commentaire }),
    }),
  annuler: (champId: number) => appel<ReponseDecision>(`/champs/${champId}/annuler`, { method: "POST" }),
  annulerDerniere: (ficheId: number) => appel<ReponseDecision>(`/fiches/${ficheId}/annuler`, { method: "POST" }),
  validerFiche: (ficheId: number) => appel<FicheDetail>(`/fiches/${ficheId}/valider`, { method: "POST" }),
  modifierSalarie: (ficheId: number, salarie: string) =>
    appel<FicheDetail>(`/fiches/${ficheId}/salarie`, { method: "PUT", body: JSON.stringify({ salarie }) }),
  controleurs: () => appel<Controleur[]>("/controleurs"),
  creerControleur: (nom: string) => appel<Controleur>("/controleurs", { method: "POST", body: JSON.stringify({ nom }) }),
  desactiverControleur: (id: number) => appel<Controleur>(`/controleurs/${id}`, { method: "DELETE" }),
  affecter: (ficheId: number, controleurId: number | null) =>
    appel<FicheDetail>(`/fiches/${ficheId}/controleur`, { method: "PUT", body: JSON.stringify({ controleur_id: controleurId }) }),
};

/** Import, suivi et exports : uniquement avec le serveur (pas dans la version de test). */
export const serveurSeul = {
  config: () => appel<ConfigServeur>("/config"),
  moi: () => appel<{ authentification: boolean; nom?: string; identifiant?: string }>("/moi"),
  documents: () => appel<Traitement[]>("/documents"),
  importer: async (fichiers: File[], mois: string, entreprise: string, salaries: Record<string, string>,
                   controleurId: number | null) => {
    const fd = new FormData();
    fichiers.forEach((f) => fd.append("fichiers", f));
    fd.append("mois", mois);
    if (entreprise.trim()) fd.append("entreprise", entreprise.trim());
    fd.append("salaries", JSON.stringify(salaries));
    if (controleurId != null) fd.append("controleur_id", String(controleurId));
    const r = await fetch("/api/documents", { method: "POST", body: fd,
      headers: { "X-Utilisateur": encodeURIComponent(utilisateur.lire()) } });
    if (!r.ok) { let m = `${r.status}`; try { m = (await r.json()).detail ?? m; } catch { /* */ } throw new ErreurApi(String(m)); }
    return (await r.json()) as Traitement[];
  },
  // Lien de téléchargement : l'auteur passe en paramètre (un lien ne porte pas d'en-tête).
  urlExportFiche: (id: number, format: "csv" | "xlsx") =>
    `/api/fiches/${id}/export?format=${format}&utilisateur=${encodeURIComponent(utilisateur.lire())}`,
  urlExportMois: (mois: string, format: "csv" | "xlsx", entreprise?: string) =>
    `/api/exports?mois=${mois}&format=${format}${entreprise ? `&entreprise=${encodeURIComponent(entreprise)}` : ""}&utilisateur=${encodeURIComponent(utilisateur.lire())}`,
};

async function local<T>(f: () => Promise<T>): Promise<T> {
  try { return await f(); } catch (e) { throw e instanceof Refus ? new ErreurApi(e.message) : e; }
}
const simule: typeof serveur = {
  fiches: () => local(() => demo.fiches()),
  fiche: (id) => local(() => demo.fiche(id)),
  champs: (id, filtre) => local(() => demo.champs(id, filtre)),
  decider: (c, d, v, k) => local(() => demo.decider(c, d, v, k, utilisateur.lire())),
  annuler: (c) => local(() => demo.annuler(c, utilisateur.lire())),
  annulerDerniere: (f) => local(() => demo.annulerDerniere(f, utilisateur.lire())),
  validerFiche: (f) => local(() => demo.validerFiche(f, utilisateur.lire())),
  modifierSalarie: () => Promise.reject(new ErreurApi("Non disponible dans la version de test")),
  controleurs: () => local(() => demo.controleurs()),
  creerControleur: (nom) => local(() => demo.creerControleur(nom, utilisateur.lire())),
  desactiverControleur: (id) => local(() => demo.desactiverControleur(id, utilisateur.lire())),
  affecter: (f, k) => local(() => demo.affecter(f, k, utilisateur.lire())),
};
export const api = DEMO ? simule : serveur;

/** Adresse d'une image (case, contexte ligne, page surlignée). */
export function urlImage(type: "case" | "contexte" | "page", champId: number, pageId: number): Promise<string> {
  if (DEMO) return imageDemo(type, champId);
  return Promise.resolve(type === "case" ? `/api/champs/${champId}/capture`
    : type === "contexte" ? `/api/champs/${champId}/contexte` : `/api/pages/${pageId}/image?surligner=${champId}`);
}

export const heures = (min: number | null | undefined) =>
  min == null ? "—" : `${Math.floor(min / 60)}:${String(min % 60).padStart(2, "0")}`;

export const libelleValeur = (v: string | null | undefined) => (v == null ? "illisible" : v);
