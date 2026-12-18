import { useEffect, useMemo, useState } from "react";
import { api, DEMO, serveurSeul } from "./api";
import { Pastille } from "./Pastille";
import type { FicheResume } from "./types";

const MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
  "novembre", "décembre"];
export const libelleMois = (m: string) => `${MOIS[Number(m.slice(5, 7)) - 1]} ${m.slice(0, 4)}`;

export default function ListeFiches() {
  const [fiches, setFiches] = useState<FicheResume[] | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [statut, setStatut] = useState("");
  const [couleur, setCouleur] = useState("");
  const [sel, setSel] = useState(0);
  const [moisExport, setMoisExport] = useState("");

  useEffect(() => { api.fiches().then(setFiches).catch((e) => setErreur(String(e.message ?? e))); }, []);
  const visibles = useMemo(
    () => (fiches ?? []).filter((f) => (!statut || f.statut === statut) && (!couleur || f.couleur === couleur)),
    [fiches, statut, couleur]);

  useEffect(() => {
    const f = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement).closest("input, select, textarea")) return;
      if (e.key === "ArrowDown") { e.preventDefault(); setSel((s) => Math.min(s + 1, visibles.length - 1)); }
      if (e.key === "ArrowUp") { e.preventDefault(); setSel((s) => Math.max(s - 1, 0)); }
      if (e.key === "Enter" && visibles[sel]) { e.preventDefault(); location.hash = `#fiche-${visibles[sel].id}`; }
    };
    window.addEventListener("keydown", f);
    return () => window.removeEventListener("keydown", f);
  }, [visibles, sel]);

  return (
    <main className="p-6 max-w-6xl w-full mx-auto">
      <div className="flex items-end gap-4 mb-4">
        <h1 className="text-xl font-semibold flex-1">Liste des fiches</h1>
        <select aria-label="Filtrer par statut" className="border rounded px-2 py-1 text-sm" value={statut}
                onChange={(e) => setStatut(e.target.value)}>
          <option value="">Tous les statuts</option>
          <option value="a_traiter">À traiter</option><option value="en_cours">En cours</option>
          <option value="validee">Validée</option><option value="exportee">Exportée</option>
        </select>
        <select aria-label="Filtrer par couleur" className="border rounded px-2 py-1 text-sm" value={couleur}
                onChange={(e) => setCouleur(e.target.value)}>
          <option value="">Toutes les couleurs</option>
          <option value="orange">Orange</option><option value="rouge">Rouge</option><option value="vert">Vert</option>
        </select>
      </div>
      {erreur && <p className="text-red-700">Erreur : {erreur}</p>}
      {fiches && visibles.length === 0 && (
        <p className="text-slate-500">Aucune fiche. {DEMO ? "" : <a className="text-sky-700 underline" href="#import">Importez un PDF</a>}</p>)}
      {visibles.length > 0 && (
        <table className="w-full bg-white rounded shadow-sm text-sm">
          <thead className="text-left text-slate-500 border-b">
            <tr>
              <th className="p-2">Entreprise</th><th className="p-2">Salarié</th><th className="p-2">Mois</th>
              <th className="p-2">Score</th><th className="p-2">Cases à vérifier</th><th className="p-2">Statut</th>
              <th className="p-2">Document</th>
            </tr>
          </thead>
          <tbody>
            {visibles.map((f, i) => (
              <tr key={f.id} data-testid={`fiche-${f.id}`}
                  className={`border-b cursor-pointer hover:bg-sky-50 ${i === sel ? "bg-sky-50 outline-2 outline-sky-400" : ""}`}
                  onClick={() => (location.hash = `#fiche-${f.id}`)}>
                <td className="p-2">{f.entreprise ?? "—"}</td>
                <td className="p-2 font-medium">{f.salarie ?? <span className="text-red-700">non renseigné</span>}</td>
                <td className="p-2">{libelleMois(f.mois)}</td>
                <td className="p-2"><Pastille couleur={f.couleur} texte={f.score == null ? "—" : `${f.score}/100`} /></td>
                <td className="p-2">
                  {f.statut_traitement !== "lu" ? <span className="text-red-700">{f.motif}</span> : (
                    <>{f.nb_restants} restante{f.nb_restants > 1 ? "s" : ""} sur {f.nb_a_verifier}
                      {f.nb_refuses > 0 && <span className="ml-2 text-red-700">({f.nb_refuses} refusée{f.nb_refuses > 1 ? "s" : ""})</span>}</>
                  )}
                </td>
                <td className="p-2">{f.statut_libelle}</td>
                <td className="p-2 text-slate-500">{f.document} · p. {f.page}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {!DEMO && fiches && fiches.length > 0 && (() => {
        const moisDispo = [...new Set(fiches.map((f) => f.mois))].sort().reverse();
        const m = moisExport || moisDispo[0];
        const prets = fiches.filter((f) => f.mois === m && (f.statut === "validee" || f.statut === "exportee")).length;
        const total = fiches.filter((f) => f.mois === m).length;
        return (
          <section className="mt-4 bg-white rounded shadow-sm p-3 flex flex-wrap items-center gap-3 text-sm">
            <b>Export du mois</b>
            <select aria-label="Mois à exporter" className="border rounded px-2 py-1" value={m} onChange={(e) => setMoisExport(e.target.value)}>
              {moisDispo.map((x) => <option key={x} value={x}>{libelleMois(x)}</option>)}</select>
            <span className="text-slate-600">{prets} fiche(s) validée(s) sur {total}</span>
            {prets > 0 ? <>
              <a data-testid="export-mois-csv" className="rounded border border-sky-600 text-sky-700 px-2 py-1" href={serveurSeul.urlExportMois(m, "csv")}
                 onClick={() => setTimeout(() => api.fiches().then(setFiches), 800)}>CSV (paie)</a>
              <a data-testid="export-mois-xlsx" className="rounded border border-sky-600 text-sky-700 px-2 py-1" href={serveurSeul.urlExportMois(m, "xlsx")}
                 onClick={() => setTimeout(() => api.fiches().then(setFiches), 800)}>Excel</a>
            </> : <span className="text-slate-400">validez au moins une fiche pour exporter</span>}
            {prets > 0 && prets < total && <span className="text-amber-700">Les fiches non validées ne sont pas exportées.</span>}
          </section>);
      })()}
      <p className="mt-3 text-xs text-slate-500">Tri : fiches orange d'abord (ce sont elles qui demandent du travail),
        puis rouges, puis vertes. <kbd>↑</kbd> <kbd>↓</kbd> pour choisir, <kbd>Entrée</kbd> pour ouvrir.</p>
    </main>
  );
}
