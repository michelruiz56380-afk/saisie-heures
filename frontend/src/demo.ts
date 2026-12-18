// Mode démonstration (build VITE_DEMO=1) : l'API est simulée dans le navigateur, sans serveur.
// Port fidèle des règles Python (normalisation de la saisie, recalcul C2/C3, décisions, annulation,
// clôture). L'état des décisions est gardé dans le navigateur du testeur (localStorage).
import type { Champ, Controleur, DecisionType, FicheDetail, FicheResume, LigneTotal, ReponseDecision, SemaineTotal, Totaux } from "./types";

interface ChampDemo extends Champ { ordre: number; rect_ligne: [number, number, number, number] | null }
interface FicheDemo { fiche: FicheDetail; image: string; largeur: number; hauteur: number; champs: ChampDemo[] }
interface Donnees { version: number; pseudonymise: boolean; fiches: FicheDemo[] }
interface Historique { id: number; champ_id: number; decision: DecisionType; valeur_apres: string | null;
  commentaire: string | null; auteur: string; horodatage: string; annulee: boolean }
interface Etat {
  champs: Record<number, Pick<Champ, "decision" | "valeur_finale" | "decide_par" | "decide_le" | "commentaire">>;
  fiches: Record<number, { statut: FicheResume["statut"]; valide_par: string | null; valide_le: string | null }>;
  historique: Historique[];
  journal: { utilisateur: string; action: string; objet: string; avant: unknown; apres: unknown; horodatage: string }[];
  controleurs?: { id: number; nom: string; actif: boolean }[];
  affectations?: Record<number, number | null>;
}

const CLE = "demo-etat-v1";
export class Refus extends Error {}
let donnees: Donnees | null = null;
let etat: Etat = { champs: {}, fiches: {}, historique: [], journal: [] };

async function charger(): Promise<Donnees> {
  if (donnees) return donnees;
  const r = await fetch("donnees.json");
  donnees = (await r.json()) as Donnees;
  try { const s = localStorage.getItem(CLE); if (s) etat = JSON.parse(s); } catch { /* navigateur sans stockage */ }
  return donnees;
}
const sauver = () => { try { localStorage.setItem(CLE, JSON.stringify(etat)); } catch { /* */ } };
export function reinitialiser() { etat = { champs: {}, fiches: {}, historique: [], journal: [] }; sauver(); }
export const estPseudonymise = async () => (await charger()).pseudonymise;

const maintenant = () => {
  const d = new Date(), p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
};

// ------------------------------------------------------------ normalisation (port de normalisation.py)
type Etat_ = "ok" | "vide" | "repos" | "invalide" | "illisible";
interface Valeur { etat: Etat_; texte: string | null; minutes: number | null }
const V = (etat: Etat_, texte: string | null = null, minutes: number | null = null): Valeur => ({ etat, texte, minutes });
const INCONNUE = V("illisible");
const nettoyer = (s: string) => s.normalize("NFKC").trim().replace(/\s+/g, "");
const estVide = (s: string | null) => s == null || nettoyer(s) === "" || ["-", "–", "—", "_", "/", "x", "X"].includes(nettoyer(s));
const estRepos = (s: string) => /^r(e(p(o(s)?)?)?)?\.?$/i.test(s);
const pad = (n: number) => String(n).padStart(2, "0");
const duree = (m: number) => V("ok", `${Math.floor(m / 60)}:${pad(m % 60)}`, m);

function heure(brut: string | null): Valeur {
  if (estVide(brut)) return V("vide", "Vide");
  const s = nettoyer(brut!);
  if (estRepos(s)) return V("repos", "Repos");
  const m = s.match(/^(\d{1,2})(?:[hH:.](\d{2})?|[hH])$/) ?? s.match(/^(\d{1,2})$/);
  if (!m) return V("invalide");
  const h = Number(m[1]), mn = m[2] ? Number(m[2]) : 0;
  if (h > 23 || mn > 59) return V("invalide");
  return V("ok", `${pad(h)}:${pad(mn)}`, h * 60 + mn);
}
function dureeDe(brut: string | null): Valeur {
  if (estVide(brut)) return V("vide", "Vide");
  const s = nettoyer(brut!);
  if (estRepos(s)) return V("repos", "Repos", 0);
  let m = s.match(/^(\d{1,3})(?:[hH](\d{2})?|[:.](\d{2}))$/);
  if (m) { const mn = Number(m[2] ?? m[3] ?? 0); return mn > 59 ? V("invalide") : duree(Number(m[1]) * 60 + mn); }
  m = s.match(/^(\d{1,3})(?:,(\d{1,2}))?$/);
  if (m) {
    const frac = m[2] ? Number(m[2]) / 10 ** m[2].length : 0, min = Number(m[1]) * 60 + frac * 60;
    return Math.abs(min - Math.round(min)) > 1e-6 ? V("invalide") : duree(Math.round(min));
  }
  return V("invalide");
}
function date(brut: string | null): Valeur {
  if (estVide(brut)) return V("vide", "Vide");
  const m = nettoyer(brut!).match(/^(\d{1,2})(?:[/.-]\d{1,2}(?:[/.-]\d{2,4})?)?$/);
  if (!m) return V("invalide");
  const j = Number(m[1]);
  return j >= 1 && j <= 31 ? V("ok", String(j), j) : V("invalide");
}
const normaliser = (type: string, brut: string | null) =>
  type === "date" ? date(brut) : type === "total_jour" || type === "total_semaine" ? dureeDe(brut) : heure(brut);

function valeurDeTexte(type: string, texte: string | null): Valeur {
  if (texte == null) return INCONNUE;
  if (texte === "Vide") return V("vide", "Vide");
  const v = normaliser(type, texte);
  return ["ok", "vide", "repos"].includes(v.etat) ? v : INCONNUE;
}

function normaliserSaisie(type: string, saisie: string | undefined): string {
  const s = (saisie ?? "").trim();
  if (!s) throw new Refus("valeur à saisir : HH:MM, « Repos » ou « Vide »");
  if (s.toLowerCase() === "vide") return "Vide";
  if (s.toLowerCase() === "repos") { if (type === "date") throw new Refus("une date ne peut pas valoir « Repos »"); return "Repos"; }
  const v = normaliser(type, s);
  if (v.etat !== "ok") throw new Refus(`saisie « ${s} » refusée`);
  return v.texte!;
}

// ------------------------------------------------------------ recalcul (port de recalcul.py)
const HORAIRES = ["matin_debut", "matin_fin", "aprem_debut", "aprem_fin"];
const PLAGES: [string, string][] = [["matin_debut", "matin_fin"], ["aprem_debut", "aprem_fin"]];
const txt = (m: number | null) => (m == null ? null : `${Math.floor(m / 60)}:${pad(m % 60)}`);

function calculLigne(v: Record<string, Valeur>): [number | null, string | null] {
  const h = HORAIRES.filter((t) => t in v).map((t) => v[t]);
  if (h.some((x) => x.etat === "illisible")) return [null, "valeur inconnue sur la ligne"];
  if (h.some((x) => x.etat === "repos") && h.some((x) => x.etat === "ok")) return [null, "« Repos » et des horaires sur la même ligne"];
  let total = 0;
  for (const [d, f] of PLAGES) {
    const vd = v[d], vf = v[f];
    if (!vd || !vf) continue;
    if (vd.etat === "ok" && vf.etat === "ok") {
      if (vf.minutes! <= vd.minutes!) return [null, "heure de fin antérieure ou égale au début"];
      total += vf.minutes! - vd.minutes!;
    } else if ((vd.etat === "ok") !== (vf.etat === "ok")) return [null, "plage horaire incomplète"];
  }
  const mf = v.matin_fin, ad = v.aprem_debut;
  if (mf && ad && mf.etat === "ok" && ad.etat === "ok" && ad.minutes! < mf.minutes!) return [null, "l'après-midi commence avant la fin du matin"];
  return [total, null];
}

function recalculer(champs: Champ[]): Totaux {
  const lignes = new Map<string, { bloc: number; ligne: number; date: string | null; v: Record<string, Valeur> }>();
  const ts = new Map<number, Valeur>();
  for (const c of champs) {
    const val = valeurDeTexte(c.type, c.valeur_courante);
    if (c.ligne != null) {
      const k = `${c.bloc}:${c.ligne}`;
      if (!lignes.has(k)) lignes.set(k, { bloc: c.bloc, ligne: c.ligne, date: null, v: {} });
      const l = lignes.get(k)!; l.v[c.type] = val; if (c.date) l.date = c.date;
    } else if (c.type === "total_semaine") ts.set(c.bloc, val);
  }
  const res: LigneTotal[] = [...lignes.values()].sort((a, b) => a.bloc - b.bloc || a.ligne - b.ligne).map((l) => {
    const [d, probleme] = calculLigne(l.v);
    const tj = l.v.total_jour;
    const ecrit = tj && (tj.etat === "ok" || tj.etat === "repos") ? tj.minutes : null;
    const c2 = tj && tj.etat === "illisible" ? "inconnu" : ecrit == null || d == null ? "non_evaluable" : ecrit === d ? "ok" : "echec";
    return { bloc: l.bloc, ligne: l.ligne, date: l.date, duree_minutes: d, total_ecrit_minutes: ecrit, c2, probleme };
  });
  const blocs = [...new Set([...res.map((l) => l.bloc), ...ts.keys()])].sort((a, b) => a - b);
  const semaines: SemaineTotal[] = blocs.map((b) => {
    const lrs = res.filter((l) => l.bloc === b);
    const manq = lrs.filter((l) => l.duree_minutes == null).length;
    const calc = manq ? null : lrs.reduce((s, l) => s + l.duree_minutes!, 0);
    const t = ts.get(b);
    const ecrit = t && (t.etat === "ok" || t.etat === "repos") ? t.minutes : null;
    const c3 = t == null || ecrit == null || calc == null ? "non_evaluable" : ecrit === calc ? "ok" : "echec";
    return { bloc: b, duree_calculee_minutes: calc, total_ecrit_minutes: ecrit, c3, jours_non_calculables: manq,
             duree_calculee: txt(calc), total_ecrit: txt(ecrit) };
  });
  const manq = res.filter((l) => l.duree_minutes == null).length;
  const mois = manq ? null : res.reduce((s, l) => s + l.duree_minutes!, 0);
  return { lignes: res, semaines, mois_minutes: mois, mois: txt(mois), jours_non_calculables: manq };
}

// ------------------------------------------------------------ service (port de service.py)
const STATUTS: Record<FicheResume["statut"], string> = { a_traiter: "À traiter", en_cours: "En cours", validee: "Validée", exportee: "Exportée" };
const ORDRE: Record<string, number> = { orange: 0, rouge: 1, vert: 2 };

function champCourant(c: ChampDemo): ChampDemo {
  const e = etat.champs[c.id];
  const vierge = { decision: null, valeur_finale: null, decide_par: null, decide_le: null, commentaire: null };
  const m: ChampDemo = { ...c, ...vierge, ...(e ?? {}) };
  m.valeur_courante = m.decision === "valider" || m.decision === "modifier" ? m.valeur_finale : m.decision === "refuser" ? null : m.valeur_proposee;
  return m;
}
function ficheDe(id: number): FicheDemo {
  const f = donnees!.fiches.find((x) => x.fiche.id === id);
  if (!f) throw new Refus("fiche introuvable");
  return f;
}
function chercherChamp(id: number): [FicheDemo, ChampDemo] {
  for (const f of donnees!.fiches) { const c = f.champs.find((x) => x.id === id); if (c) return [f, c]; }
  throw new Refus("champ introuvable");
}
function resume(f: FicheDemo): FicheDetail {
  const cs = f.champs.map(champCourant), e = etat.fiches[f.fiche.id];
  const statut = e?.statut ?? "a_traiter";
  const kid = etat.affectations?.[f.fiche.id] ?? null;
  const k = kid == null ? null : (etat.controleurs ?? []).find((x) => x.id === kid) ?? null;
  return { ...f.fiche, controleur_id: k ? k.id : null, controleur: k ? k.nom : null, statut, statut_libelle: STATUTS[statut], valide_par: e?.valide_par ?? null, valide_le: e?.valide_le ?? null,
    nb_champs: cs.length, nb_a_verifier: cs.filter((c) => c.statut_auto !== "vert").length,
    nb_restants: cs.filter((c) => c.statut_auto !== "vert" && !c.decision).length,
    nb_refuses: cs.filter((c) => c.decision === "refuser").length, totaux: recalculer(cs) };
}
const journaliser = (utilisateur: string, action: string, objet: string, avant: unknown, apres: unknown) =>
  etat.journal.push({ utilisateur, action, objet, avant, apres, horodatage: maintenant() });

function modifiable(fiche: FicheDemo, auteur: string) {
  const id = fiche.fiche.id, e = etat.fiches[id] ?? { statut: "a_traiter", valide_par: null, valide_le: null };
  if (e.statut === "exportee") throw new Refus("fiche exportée");
  if (e.statut === "validee") journaliser(auteur, "reouverture", `fiche:${id}`, "validee", "en_cours");
  etat.fiches[id] = { statut: "en_cours", valide_par: null, valide_le: null };
}
function derniere(ficheId: number) {
  const ids = new Set(ficheDe(ficheId).champs.map((c) => c.id));
  return [...etat.historique].reverse().find((h) => !h.annulee && ids.has(h.champ_id)) ?? null;
}
function reponse(champId: number): ReponseDecision {
  const [f, c] = chercherChamp(champId), r = resume(f);
  return { champ: champCourant(c), totaux: r.totaux,
    fiche: { id: r.id, statut: r.statut, statut_libelle: r.statut_libelle, nb_a_verifier: r.nb_a_verifier, nb_restants: r.nb_restants, nb_refuses: r.nb_refuses },
    derniere_decision: derniere(f.fiche.id) };
}
const auteur = (nom: string) => nom.trim().slice(0, 80) || "operateur";

const listeControleurs = (): Controleur[] => (etat.controleurs ?? []).filter((k) => k.actif)
  .map((k) => ({ ...k, nb_fiches_ouvertes: donnees!.fiches.filter((f) => etat.affectations?.[f.fiche.id] === k.id
    && ["a_traiter", "en_cours"].includes(etat.fiches[f.fiche.id]?.statut ?? "a_traiter")).length }))
  .sort((a, b) => a.nom.localeCompare(b.nom, "fr", { sensitivity: "base" }));

export const demo = {
  async controleurs() { await charger(); return listeControleurs(); },
  async creerControleur(nom: string, qui: string) {
    await charger();
    const n = nom.split(/\s+/).filter(Boolean).join(" ").slice(0, 80);
    if (!n) throw new Refus("nom du contrôleur vide");
    etat.controleurs ??= [];
    let k = etat.controleurs.find((x) => x.nom.toLowerCase() === n.toLowerCase());
    if (k) k.actif = true;
    else { k = { id: Math.max(0, ...etat.controleurs.map((x) => x.id)) + 1, nom: n, actif: true }; etat.controleurs.push(k);
      journaliser(auteur(qui), "controleur_creation", `controleur:${k.id}`, null, n); }
    sauver();
    return listeControleurs().find((x) => x.id === k!.id)!;
  },
  async desactiverControleur(id: number, qui: string) {
    await charger();
    const k = (etat.controleurs ?? []).find((x) => x.id === id);
    if (!k) throw new Refus("contrôleur introuvable");
    k.actif = false; journaliser(auteur(qui), "controleur_desactivation", `controleur:${id}`, k.nom, null); sauver();
    return { ...k, nb_fiches_ouvertes: 0 };
  },
  async affecter(ficheId: number, controleurId: number | null, qui: string) {
    await charger();
    const f = ficheDe(ficheId), avant = resume(f);
    if (avant.statut === "exportee") throw new Refus("fiche exportée : le contrôleur ne peut plus être changé");
    const k = controleurId == null ? null : (etat.controleurs ?? []).find((x) => x.id === controleurId && x.actif);
    if (controleurId != null && !k) throw new Refus("contrôleur introuvable ou désactivé");
    etat.affectations ??= {};
    etat.affectations[ficheId] = controleurId;
    journaliser(auteur(qui), "affectation", `fiche:${ficheId}`, avant.controleur, k ? k.nom : null); sauver();
    return resume(f);
  },
  async fiches(): Promise<FicheResume[]> {
    const d = await charger();
    return d.fiches.map(resume).sort((a, b) =>
      Number(["validee", "exportee"].includes(a.statut)) - Number(["validee", "exportee"].includes(b.statut)) ||
      (ORDRE[a.couleur] ?? 9) - (ORDRE[b.couleur] ?? 9) || (a.salarie ?? "").localeCompare(b.salarie ?? ""));
  },
  async fiche(id: number) { await charger(); return resume(ficheDe(id)); },
  async champs(id: number, filtre: "a_verifier" | "tous") {
    await charger();
    const cs = ficheDe(id).champs.map(champCourant);
    if (filtre === "tous") return cs.sort((a, b) => a.bloc - b.bloc || (a.ligne ?? 99) - (b.ligne ?? 99) || a.ordre - b.ordre);
    return cs.filter((c) => c.statut_auto !== "vert").sort((a, b) => a.ordre - b.ordre);
  },
  async decider(id: number, decision: DecisionType, valeur: string | undefined, commentaire: string | undefined, nom: string) {
    await charger();
    const [f, brut] = chercherChamp(id), c = champCourant(brut), qui = auteur(nom);
    let finale: string | null, comm: string | null = commentaire?.trim() || null;
    if (decision === "valider") {
      if (!c.validable) throw new Refus("aucune valeur exploitable n'a été lue : utilisez « Modifier » ou « Refuser »");
      finale = c.valeur_proposee;
    } else if (decision === "modifier") finale = normaliserSaisie(c.type, valeur);
    else { if (!comm) throw new Refus("un commentaire est obligatoire pour refuser un champ"); finale = null; }
    modifiable(f, qui);
    const horo = maintenant();
    etat.champs[id] = { decision, valeur_finale: finale, decide_par: qui, decide_le: horo, commentaire: comm };
    etat.historique.push({ id: etat.historique.length + 1, champ_id: id, decision, valeur_apres: finale, commentaire: comm, auteur: qui, horodatage: horo, annulee: false });
    journaliser(qui, `decision:${decision}`, `champ:${id}:${c.code}`, c.valeur_courante, { decision, valeur: finale, commentaire: comm });
    sauver();
    return reponse(id);
  },
  async annuler(id: number, nom: string) {
    await charger();
    const [f, c] = chercherChamp(id), qui = auteur(nom);
    const actives = etat.historique.filter((h) => h.champ_id === id && !h.annulee);
    if (!actives.length) throw new Refus("aucune décision à annuler sur ce champ");
    modifiable(f, qui);
    actives[actives.length - 1].annulee = true;
    const prec = actives[actives.length - 2];
    if (prec) etat.champs[id] = { decision: prec.decision, valeur_finale: prec.valeur_apres, decide_par: prec.auteur, decide_le: prec.horodatage, commentaire: prec.commentaire };
    else delete etat.champs[id];
    journaliser(qui, "annulation", `champ:${id}:${c.code}`, null, etat.champs[id] ?? null);
    sauver();
    return reponse(id);
  },
  async annulerDerniere(ficheId: number, nom: string) {
    await charger();
    const d = derniere(ficheId);
    if (!d) throw new Refus("aucune décision à annuler sur cette fiche");
    return demo.annuler(d.champ_id, nom);
  },
  async validerFiche(ficheId: number, nom: string) {
    await charger();
    const f = ficheDe(ficheId), r = resume(f), qui = auteur(nom);
    if (r.statut === "validee" || r.statut === "exportee") throw new Refus(`fiche déjà ${r.statut_libelle.toLowerCase()}`);
    if (r.nb_restants) throw new Refus(`${r.nb_restants} case(s) à vérifier sans décision`);
    if (r.nb_refuses) throw new Refus(`${r.nb_refuses} case(s) refusée(s) : en attente du superviseur`);
    etat.fiches[ficheId] = { statut: "validee", valide_par: qui, valide_le: maintenant() };
    journaliser(qui, "validation_fiche", `fiche:${ficheId}`, r.statut, "validee");
    sauver();
    return resume(f);
  },
  journal: () => etat.journal,
};

// ------------------------------------------------------------ images (recadrage dans le navigateur)
const pages = new Map<string, Promise<HTMLImageElement>>();
const cache = new Map<string, Promise<string>>();
function imagePage(nom: string) {
  // Chargée par fetch puis en blob: : le canvas reste « propre » même si la page est servie dans un cadre isolé.
  if (!pages.has(nom)) pages.set(nom, fetch(nom).then((r) => r.blob()).then((b) => new Promise((ok, ko) => {
    const i = new Image(); i.onload = () => ok(i); i.onerror = ko; i.src = URL.createObjectURL(b);
  })));
  return pages.get(nom)!;
}
async function recadrer(img: HTMLImageElement, x: number, y: number, w: number, h: number, mx: number, my: number,
                        cadre: [number, number, number, number] | null, couleur: string, surligner = false): Promise<string> {
  const x0 = Math.max(0, Math.round(x - mx)), y0 = Math.max(0, Math.round(y - my));
  const x1 = Math.min(img.naturalWidth, Math.round(x + w + mx)), y1 = Math.min(img.naturalHeight, Math.round(y + h + my));
  const cv = document.createElement("canvas"); cv.width = x1 - x0; cv.height = y1 - y0;
  const g = cv.getContext("2d")!;
  g.drawImage(img, x0, y0, cv.width, cv.height, 0, 0, cv.width, cv.height);
  if (cadre) {
    const [cx, cy, cw, ch] = cadre;
    if (surligner) { g.fillStyle = "rgba(255,220,0,0.35)"; g.fillRect(cx - x0 - 4, cy - y0 - 4, cw + 8, ch + 8); }
    g.strokeStyle = couleur; g.lineWidth = surligner ? 4 : 3;
    g.strokeRect(cx - x0 - 2, cy - y0 - 2, cw + 4, ch + 4);
  }
  return cv.toDataURL("image/png");
}

/** Images du pop-up : « case » (marge 15 % / 50 %, cadre rouge), « contexte » (ligne ou bloc, cadre orange), « page » (surlignée). */
export function imageDemo(type: "case" | "contexte" | "page", champId: number): Promise<string> {
  const cle = `${type}:${champId}`;
  if (!cache.has(cle)) cache.set(cle, (async () => {
    await charger();
    const [f, c] = chercherChamp(champId);
    const img = await imagePage(f.image), p = c.position, cadre: [number, number, number, number] = [p.x, p.y, p.largeur, p.hauteur];
    if (type === "case") return recadrer(img, p.x, p.y, p.largeur, p.hauteur, p.largeur * 0.15, p.hauteur * 0.5, cadre, "#e00000");
    if (type === "page") return recadrer(img, 0, 0, img.naturalWidth, img.naturalHeight, 0, 0, cadre, "#ff8c00", true);
    if (c.rect_ligne) { const [x, y, w, h] = c.rect_ligne; return recadrer(img, x, y, w, h, 12, Math.max(10, h * 0.5), cadre, "#ff8c00"); }
    const bloc = f.champs.filter((x) => x.bloc === c.bloc).map((x) => x.position);
    const bx = Math.min(...bloc.map((q) => q.x)), by = Math.min(...bloc.map((q) => q.y));
    const bw = Math.max(...bloc.map((q) => q.x + q.largeur)) - bx, bh = Math.max(...bloc.map((q) => q.y + q.hauteur)) - by;
    return recadrer(img, bx, by, bw, bh, 12, 14, cadre, "#ff8c00");
  })());
  return cache.get(cle)!;
}
