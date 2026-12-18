import { useEffect, useRef } from "react";
import { erreurSaisie, masquer, placeholder } from "./saisie";
import type { Champ } from "./types";

export type Mode = "modifier" | "refuser";

interface Props {
  champ: Champ; mode: Mode; texte: string; setTexte: (s: string) => void;
  confirmer: () => void; annuler: () => void; grand?: boolean;
}

export default function Saisie({ champ, mode, texte, setTexte, confirmer, annuler, grand }: Props) {
  const ref = useRef<HTMLInputElement>(null);
  useEffect(() => { ref.current?.focus(); ref.current?.select(); }, [mode, champ.id]);
  const erreur = mode === "modifier" && texte ? erreurSaisie(champ.type, texte) : null;
  const touches = (e: React.KeyboardEvent) => {
    if (e.key === "Enter") { e.preventDefault(); e.stopPropagation(); confirmer(); }
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); annuler(); }
  };
  if (mode === "refuser") {
    return (
      <div className="flex flex-col gap-1" onClick={(e) => e.stopPropagation()}>
        <label className="text-xs text-slate-600">Commentaire obligatoire pour le superviseur</label>
        <div className="flex gap-2">
          <input ref={ref} data-testid="saisie-commentaire" value={texte} onChange={(e) => setTexte(e.target.value)}
                 onKeyDown={touches} placeholder="ex. chiffre raturé, illisible même sur la capture"
                 className="flex-1 border border-red-300 rounded px-2 py-1" />
          <button className="rounded bg-red-600 text-white px-3 disabled:opacity-40" disabled={!texte.trim()}
                  onClick={confirmer}>Refuser <kbd>Entrée</kbd></button>
          <button className="text-slate-500 text-sm" onClick={annuler}>Échap</button>
        </div>
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-1" onClick={(e) => e.stopPropagation()}>
      <div className="flex flex-wrap gap-2 items-center">
        <input ref={ref} data-testid="saisie-valeur" value={texte} placeholder={placeholder(champ.type)}
               onChange={(e) => setTexte(masquer(champ.type, e.target.value))} onKeyDown={touches}
               className={`border rounded px-2 py-1 font-mono ${grand ? "text-2xl w-36" : "w-24"} ${erreur ? "border-red-400" : "border-sky-400"}`} />
        <button className="rounded bg-sky-600 text-white px-3 py-1 disabled:opacity-40" disabled={!!erreurSaisie(champ.type, texte)}
                onClick={confirmer}>Enregistrer <kbd>Entrée</kbd></button>
        {champ.alternative && champ.alternative !== champ.valeur_proposee && (
          <button className="rounded border border-sky-400 px-2 py-1 text-sm"
                  onClick={() => setTexte(champ.alternative!)}>Alternative : <b>{champ.alternative}</b></button>)}
        {champ.type !== "date" && (
          <button className="rounded border px-2 py-1 text-sm" onClick={() => setTexte("Repos")}>Repos</button>)}
        <button className="rounded border px-2 py-1 text-sm" onClick={() => setTexte("Vide")}>Vide</button>
        <button className="text-slate-500 text-sm" onClick={annuler}>Échap</button>
      </div>
      {erreur && <span className="text-xs text-red-700">{erreur}</span>}
    </div>
  );
}
