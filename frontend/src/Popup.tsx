import { useEffect, useState } from "react";
import { heures, libelleValeur } from "./api";
import ImageApi from "./ImageApi";
import { Pastille } from "./Pastille";
import Saisie, { type Mode } from "./Saisie";
import type { Champ, LigneTotal } from "./types";

export interface Reglages { zoom: number; contraste: number; luminosite: number }
export const REGLAGES_DEFAUT: Reglages = { zoom: 1, contraste: 1, luminosite: 1 };

interface Props {
  champ: Champ; ligne: LigneTotal | undefined; pageId: number; position: string;
  reglages: Reglages; setReglages: (r: Reglages) => void;
  mode: Mode | null; texte: string; setTexte: (s: string) => void;
  decider: (d: "valider" | "modifier" | "refuser") => void; confirmer: () => void; annulerSaisie: () => void;
  annulerDecision: () => void; fermer: () => void; ouvrirPage: () => void; verrouille: boolean;
}

export function ResumeDecision({ champ }: { champ: Champ }) {
  if (!champ.decision) return null;
  const quand = champ.decide_le ? new Date(champ.decide_le).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" }) : "";
  const qui = `${champ.decide_par ?? ""} ${quand}`.trim();
  if (champ.decision === "valider")
    return <span className="text-emerald-700">✓ Validé <b>{champ.valeur_finale}</b> <span className="text-slate-400 text-xs">{qui}</span></span>;
  if (champ.decision === "modifier")
    return <span className="text-sky-700">✎ Modifié → <b>{champ.valeur_finale}</b> <span className="text-slate-400 text-xs">{qui}</span></span>;
  return <span className="text-red-700">✗ Refusé : « {champ.commentaire} » <span className="text-slate-400 text-xs">{qui}</span></span>;
}

export default function Popup(p: Props) {
  const { champ, reglages: r } = p;
  const [largeurCase, setLargeurCase] = useState<number | null>(null);
  useEffect(() => setLargeurCase(null), [champ.id]);
  const filtre = { filter: `contrast(${r.contraste}) brightness(${r.luminosite})` };
  const reg = (k: keyof Reglages, v: number) => p.setReglages({ ...r, [k]: Math.round(v * 100) / 100 });
  const l = p.ligne;
  const c2 = l && l.total_ecrit_minutes != null ? (
    <span className={`transition-total rounded px-1.5 ${l.c2 === "ok" ? "bg-emerald-100 text-emerald-800" : l.c2 === "echec" ? "bg-amber-100 text-amber-800" : "text-slate-500"}`}>
      Total du jour : écrit {heures(l.total_ecrit_minutes)} · calculé {heures(l.duree_minutes)}
      {l.c2 === "ok" ? " ✓ cohérent" : l.c2 === "echec" ? " ✗ incohérent" : ""}
    </span>
  ) : l ? <span className="text-slate-500">Durée calculée : {l.duree_minutes == null ? `non calculable (${l.probleme})` : heures(l.duree_minutes)}</span> : null;

  return (
    <div className="fixed inset-0 z-30 bg-slate-900/40 flex items-start justify-center pt-6" onClick={p.fermer}>
      <div role="dialog" aria-label="Visualisation de la case" data-testid="popup"
           className="bg-white rounded-lg shadow-2xl w-[min(1100px,96vw)] max-h-[92vh] overflow-auto p-4 flex flex-col gap-3"
           onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center gap-3">
          <Pastille couleur={champ.statut_auto} />
          <h2 className="font-semibold">{champ.libelle_date ?? "—"} · {champ.libelle}</h2>
          <span className="text-xs text-slate-400">{p.position} · {champ.code}</span>
          <span className="flex-1" />
          <button className="text-slate-500 text-sm" onClick={p.fermer}>Fermer <kbd>Espace</kbd></button>
        </div>

        <div className="flex items-center gap-3 text-sm text-slate-600 border rounded px-3 py-1.5 bg-slate-50">
          <span>Zoom</span>
          <button aria-label="Zoom arrière" className="border rounded px-2 bg-white" onClick={() => reg("zoom", Math.max(0.5, r.zoom - 0.25))}>−</button>
          <span className="w-14 text-center whitespace-nowrap">{Math.round(r.zoom * 100)} %</span>
          <button aria-label="Zoom avant" className="border rounded px-2 bg-white" onClick={() => reg("zoom", Math.min(3, r.zoom + 0.25))}>+</button>
          <label className="flex items-center gap-1 ml-3">Contraste
            <input type="range" min={0.5} max={3} step={0.1} value={r.contraste} onChange={(e) => reg("contraste", Number(e.target.value))} /></label>
          <label className="flex items-center gap-1">Luminosité
            <input type="range" min={0.5} max={1.8} step={0.05} value={r.luminosite} onChange={(e) => reg("luminosite", Number(e.target.value))} /></label>
          <button className="text-xs underline" onClick={() => p.setReglages({ zoom: 1, contraste: 1, luminosite: 1 })}>réinitialiser</button>
          <span className="flex-1" />
          <button className="text-xs text-slate-500 underline" onClick={p.ouvrirPage}>Voir la page entière</button>
        </div>

        {/* 1. La case découpée, agrandie environ 3 fois, avec sa marge. */}
        <div className="overflow-auto flex justify-center bg-slate-100 rounded p-2">
          <ImageApi type="case" champId={champ.id} pageId={p.pageId} alt={`Case ${champ.code}`} data-testid="capture-case"
               onLoad={(e) => setLargeurCase(e.currentTarget.naturalWidth)}
               style={{ ...filtre, width: largeurCase ? largeurCase * 3 * r.zoom : undefined, imageRendering: "auto" }}
               className="max-w-none" />
        </div>
        {/* 2. La ligne entière du jour, case encadrée. */}
        <div className="overflow-auto bg-slate-100 rounded p-2">
          <ImageApi type="contexte" champId={champ.id} pageId={p.pageId} alt="Ligne entière du jour" data-testid="capture-ligne"
               style={{ ...filtre, width: `${100 * r.zoom}%` }} className="max-w-none" />
        </div>

        {/* 3. Valeur proposée et alternative, en gros. */}
        <div className="flex items-baseline gap-4 flex-wrap">
          <span className="text-4xl font-mono font-semibold" data-testid="valeur-proposee">{libelleValeur(champ.valeur_proposee)}</span>
          {champ.alternative && champ.alternative !== champ.valeur_proposee &&
            <span className="text-2xl font-mono text-slate-500">ou {champ.alternative}</span>}
          <span className="text-sm text-slate-500">
            Lecture A « {champ.lecture_a?.lisible === false ? "illisible" : champ.lecture_a?.brut ?? ""} » ·
            Lecture B « {champ.lecture_b?.lisible === false ? "illisible" : champ.lecture_b?.brut ?? ""} »
            {champ.source === "vide_sans_ia" && " · case sans encre (non envoyée à l'IA)"}
          </span>
        </div>
        <ul className="text-sm text-slate-700 list-disc pl-5">
          {champ.motifs.map((m, i) => <li key={i}><b>{m.texte}</b>{m.detail ? ` – ${m.detail}` : ""}</li>)}
          {champ.alternatives_ecartees.map((a, i) => <li key={`a${i}`} className="text-slate-500">alternative « {a.alternative} » écartée : {a.raison}</li>)}
        </ul>
        <div className="text-sm">{c2}</div>

        {/* 4. Décision. */}
        <div className="border-t pt-3 flex flex-col gap-2">
          <div className="flex items-center gap-2">
            <button data-testid="popup-valider" disabled={!champ.validable || p.verrouille}
                    title={champ.validable ? "" : "Aucune valeur lue : utilisez Modifier ou Refuser"}
                    className="rounded bg-emerald-600 text-white px-4 py-2 disabled:opacity-40"
                    onClick={(e) => { e.currentTarget.blur(); p.decider("valider"); }}>Valider <kbd>V</kbd></button>
            <button disabled={p.verrouille} className="rounded bg-red-600 text-white px-4 py-2 disabled:opacity-40"
                    onClick={(e) => { e.currentTarget.blur(); p.decider("refuser"); }}>Refuser <kbd>R</kbd></button>
            <button disabled={p.verrouille} className="rounded bg-sky-600 text-white px-4 py-2 disabled:opacity-40"
                    onClick={(e) => { e.currentTarget.blur(); p.decider("modifier"); }}>Modifier <kbd>M</kbd></button>
            <span className="ml-3"><ResumeDecision champ={champ} /></span>
            {champ.decision && <button className="text-xs underline text-slate-500" onClick={p.annulerDecision}>annuler cette décision</button>}
          </div>
          {p.mode && <Saisie champ={champ} mode={p.mode} texte={p.texte} setTexte={p.setTexte}
                             confirmer={p.confirmer} annuler={p.annulerSaisie} grand />}
        </div>
      </div>
    </div>
  );
}

export function PageEntiere({ pageId, champ, fermer }: { pageId: number; champ: Champ; fermer: () => void }) {
  const [boite, setBoite] = useState<HTMLDivElement | null>(null);
  return (
    <div className="fixed inset-0 z-40 bg-slate-900/70 flex flex-col" onClick={fermer}>
      <div className="bg-white px-4 py-2 flex text-sm"><span className="flex-1">Page entière – case {champ.code} surlignée</span>
        <button onClick={fermer}>Fermer <kbd>Échap</kbd></button></div>
      <div ref={setBoite} className="flex-1 overflow-auto" onClick={(e) => e.stopPropagation()}>
        <ImageApi type="page" champId={champ.id} pageId={pageId} alt="Page entière" className="max-w-none" onLoad={() => {
          // Positionne la vue sur la case surlignée.
          const { x, y } = champ.position;
          boite?.scrollTo({ left: Math.max(0, x - boite.clientWidth / 2), top: Math.max(0, y - boite.clientHeight / 2) });
        }} />
      </div>
    </div>
  );
}
