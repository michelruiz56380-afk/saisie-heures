import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, DEMO, heures, libelleValeur, serveurSeul } from "./api";
import { libelleMois } from "./ListeFiches";
import { Pastille } from "./Pastille";
import Popup, { PageEntiere, REGLAGES_DEFAUT, ResumeDecision, type Reglages } from "./Popup";
import Saisie, { type Mode } from "./Saisie";
import { erreurSaisie } from "./saisie";
import type { Champ, DecisionType, FicheDetail, ReponseDecision, Totaux } from "./types";

type Filtre = "a_verifier" | "tous";

function lireReglages(): Reglages {
  try { return { ...REGLAGES_DEFAUT, ...JSON.parse(localStorage.getItem("reglages") ?? "{}") }; }
  catch { return REGLAGES_DEFAUT; }
}

/** Index de la prochaine case à vérifier sans décision après `depuis` (en bouclant), sinon `depuis`. */
function suivante(champs: Champ[], depuis: number): number {
  const n = champs.length;
  for (let k = 1; k <= n; k++) {
    const i = (depuis + k) % n;
    if (!champs[i].decision && champs[i].statut_auto !== "vert") return i;
  }
  return depuis;
}

export default function Validation({ ficheId }: { ficheId: number }) {
  const [fiche, setFiche] = useState<FicheDetail | null>(null);
  const [champs, setChamps] = useState<Champ[]>([]);
  const [totaux, setTotaux] = useState<Totaux | null>(null);
  const [filtre, setFiltre] = useState<Filtre>("a_verifier");
  const [index, setIndex] = useState(0);
  const [popup, setPopup] = useState(false);
  const [pageEntiere, setPageEntiere] = useState(false);
  const [mode, setMode] = useState<Mode | null>(null);
  const [texte, setTexte] = useState("");
  const [message, setMessage] = useState<{ texte: string; erreur: boolean } | null>(null);
  const [reglages, setReglagesEtat] = useState<Reglages>(lireReglages);
  const [occupe, setOccupe] = useState(false);
  const [nomSalarie, setNomSalarie] = useState<string | null>(null);   // non nul = en cours d'édition
  const lignesRef = useRef<Record<number, HTMLTableRowElement | null>>({});

  const setReglages = (r: Reglages) => { setReglagesEtat(r); localStorage.setItem("reglages", JSON.stringify(r)); };
  const informer = (t: string, erreur = false) => setMessage({ texte: t, erreur });

  const charger = useCallback(async (f: Filtre) => {
    try {
      const [fi, cs] = await Promise.all([api.fiche(ficheId), api.champs(ficheId, f)]);
      setFiche(fi); setTotaux(fi.totaux); setChamps(cs);
      setIndex((i) => Math.min(i, Math.max(0, cs.length - 1)));
    } catch (e) { informer(String((e as Error).message), true); }
  }, [ficheId]);
  useEffect(() => { charger(filtre); }, [charger, filtre]);
  useEffect(() => { if (message && !message.erreur) { const t = setTimeout(() => setMessage(null), 2500); return () => clearTimeout(t); } }, [message]);

  const champ = champs[index];
  const verrouille = fiche?.statut === "exportee";
  const lignes = useMemo(() => new Map((totaux?.lignes ?? []).map((l) => [`${l.bloc}:${l.ligne}`, l])), [totaux]);
  const semaines = useMemo(() => new Map((totaux?.semaines ?? []).map((s) => [s.bloc, s])), [totaux]);

  useEffect(() => { lignesRef.current[champ?.id ?? -1]?.scrollIntoView({ block: "nearest" }); }, [champ?.id]);

  const appliquer = (r: ReponseDecision, avancer: boolean) => {
    setTotaux(r.totaux);
    setFiche((f) => f && { ...f, ...r.fiche, totaux: r.totaux });
    const nv = champs.map((c) => (c.id === r.champ.id ? r.champ : c));
    setChamps(nv);
    const pos = nv.findIndex((c) => c.id === r.champ.id);
    if (pos >= 0) setIndex(avancer ? suivante(nv, pos) : pos);
    setMode(null); setTexte("");
  };

  const envoyer = async (fn: () => Promise<ReponseDecision>, avancer: boolean, ok?: string) => {
    if (occupe) return;
    setOccupe(true);
    try { const r = await fn(); appliquer(r, avancer); if (ok) informer(ok); }
    catch (e) { informer(String((e as Error).message), true); }
    finally { setOccupe(false); }
  };

  const decider = (d: DecisionType) => {
    if (!champ || verrouille) return;
    if (d === "valider") {
      if (!champ.validable) { informer("Aucune valeur lue pour cette case : utilisez Modifier (M) ou Refuser (R).", true); return; }
      envoyer(() => api.decider(champ.id, "valider"), true);
    } else {
      setMode(d);
      setTexte(d === "modifier" ? (champ.valeur_courante ?? champ.alternative ?? "") : (champ.decision === "refuser" ? champ.commentaire ?? "" : ""));
    }
  };

  const confirmer = () => {
    if (!champ || !mode) return;
    if (mode === "modifier") {
      const err = erreurSaisie(champ.type, texte);
      if (err) { informer(`Saisie refusée : ${err}`, true); return; }
      envoyer(() => api.decider(champ.id, "modifier", texte.trim()), true);
    } else {
      if (!texte.trim()) { informer("Un commentaire est obligatoire pour refuser.", true); return; }
      envoyer(() => api.decider(champ.id, "refuser", undefined, texte.trim()), true);
    }
  };

  const annulerDerniere = () => envoyer(() => api.annulerDerniere(ficheId), false, "Dernière décision annulée");

  // Raccourcis clavier (spécification) : Espace, V, R, M, Entrée, ↑/↓, Ctrl+Z.
  useEffect(() => {
    const f = (e: KeyboardEvent) => {
      const dansSaisie = (e.target as HTMLElement).closest("input, textarea, select");
      if (e.key === "Escape") {
        if (pageEntiere) setPageEntiere(false); else if (mode) setMode(null); else if (popup) setPopup(false);
        return;
      }
      if (dansSaisie) return;            // la saisie garde ses touches (Entrée et Échap y sont gérées)
      if (pageEntiere) return;
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") { e.preventDefault(); annulerDerniere(); return; }
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      switch (e.key) {
        case " ": e.preventDefault(); setPopup((o) => !o); break;
        case "v": case "V": e.preventDefault(); decider("valider"); break;
        case "r": case "R": e.preventDefault(); decider("refuser"); break;
        case "m": case "M": e.preventDefault(); decider("modifier"); break;
        case "ArrowDown": e.preventDefault(); setMode(null); setIndex((i) => Math.min(i + 1, champs.length - 1)); break;
        case "ArrowUp": e.preventDefault(); setMode(null); setIndex((i) => Math.max(i - 1, 0)); break;
        case "Enter": e.preventDefault(); setMode(null); setIndex((i) => Math.min(i + 1, champs.length - 1)); break;
      }
    };
    window.addEventListener("keydown", f);
    return () => window.removeEventListener("keydown", f);
  });

  const validerFiche = async () => {
    try { const f = await api.validerFiche(ficheId); setFiche(f); informer("Fiche validée"); }
    catch (e) { informer(String((e as Error).message), true); }
  };

  if (!fiche) return <main className="p-6">{message ? <p className="text-red-700">{message.texte}</p> : "Chargement…"}</main>;
  if (fiche.statut_traitement !== "lu") return (
    <main className="p-6"><a href="#liste" className="text-sky-700">← Liste</a>
      <p className="mt-4 text-red-700">{fiche.motif}</p>
      <p className="text-slate-500 text-sm">Saisie manuelle des fiches non reconnues : prévue au lot 3.</p></main>);

  const peutValider = fiche.nb_restants === 0 && fiche.nb_refuses === 0 && fiche.statut !== "validee" && !verrouille;
  const position = champ ? `${index + 1} / ${champs.length}` : "";

  return (
    <main className="flex-1 flex flex-col">
      {/* En-tête */}
      <section className="bg-white border-b px-6 py-3 flex flex-wrap items-center gap-x-6 gap-y-2">
        <a href="#liste" className="text-sky-700 text-sm">← Liste</a>
        <div><div className="text-xs text-slate-500">Entreprise</div><div className="font-medium">{fiche.entreprise ?? "—"}</div></div>
        <div title="Liste déroulante du référentiel des salariés : lot 3">
          <div className="text-xs text-slate-500">Salarié</div>
          {nomSalarie != null ? (
            <form className="flex gap-1" onSubmit={async (e) => {
              e.preventDefault();
              try { const f = await api.modifierSalarie(ficheId, nomSalarie); setFiche((x) => x && { ...x, salarie: f.salarie }); setNomSalarie(null); informer("Salarié enregistré"); }
              catch (err) { informer((err as Error).message, true); }
            }}>
              <input autoFocus data-testid="saisie-salarie" className="border rounded px-2 py-0.5" value={nomSalarie}
                     onChange={(e) => setNomSalarie(e.target.value)} onKeyDown={(e) => e.key === "Escape" && setNomSalarie(null)} placeholder="Nom Prénom" />
              <button className="text-sm text-sky-700">OK</button>
            </form>
          ) : (
            <div className="font-medium">{fiche.salarie ?? <span className="text-red-700">non renseigné</span>}
              {!DEMO && fiche.statut !== "exportee" && <button data-testid="modifier-salarie" className="ml-2 text-xs text-sky-700 underline"
                onClick={() => setNomSalarie(fiche.salarie ?? "")}>modifier</button>}
              {fiche.entete?.motif && <span className="ml-2 text-xs text-amber-700">({fiche.entete.motif})</span>}</div>
          )}
        </div>
        <div><div className="text-xs text-slate-500">Mois</div><div className="font-medium">{libelleMois(fiche.mois)}</div></div>
        <div><div className="text-xs text-slate-500">Score</div><Pastille couleur={fiche.couleur} texte={`${fiche.score}/100`} /></div>
        <div data-testid="compteur" className="text-sm">
          <b>{fiche.nb_a_verifier}</b> cases à vérifier sur {fiche.nb_champs}
          <span className="text-slate-500"> · reste <b data-testid="restants">{fiche.nb_restants}</b></span>
          {fiche.nb_refuses > 0 && <span className="text-red-700"> · {fiche.nb_refuses} refusée(s)</span>}
        </div>
        <label className="flex items-center gap-2 text-sm cursor-pointer select-none">
          <input type="checkbox" data-testid="interrupteur" checked={filtre === "tous"}
                 onChange={(e) => { setFiltre(e.target.checked ? "tous" : "a_verifier"); setIndex(0); e.currentTarget.blur(); }} />
          {filtre === "tous" ? "Toute la fiche" : "Cases à vérifier seulement"}
        </label>
        <span className="flex-1" />
        <span className="text-sm text-slate-500">{fiche.statut_libelle}{fiche.valide_par && ` par ${fiche.valide_par}`}</span>
        {!DEMO && (fiche.statut === "validee" || fiche.statut === "exportee") && (
          <span className="flex gap-2 text-sm">
            {(["csv", "xlsx"] as const).map((fmt) => (
              <a key={fmt} data-testid={`export-${fmt}`} href={fiche.salarie ? serveurSeul.urlExportFiche(fiche.id, fmt) : undefined}
                 onClick={(e) => { if (!fiche.salarie) { e.preventDefault(); informer("Renseignez le salarié avant d'exporter.", true); return; }
                   setTimeout(() => charger(filtre), 800); }}
                 className="rounded border border-sky-600 text-sky-700 px-2 py-1">Exporter {fmt === "csv" ? "CSV" : "Excel"}</a>))}
          </span>)}
        <button data-testid="valider-fiche" disabled={!peutValider} onClick={validerFiche}
                title={peutValider ? "" : "Toutes les cases à vérifier doivent avoir une décision, sans refus"}
                className="rounded bg-emerald-700 text-white px-3 py-1.5 text-sm disabled:opacity-40">Valider la fiche</button>
      </section>
      {fiche.avertissements_conformite.length > 0 && (
        <details className="bg-amber-50 border-b border-amber-200 px-6 py-1 text-xs text-amber-900">
          <summary>{fiche.avertissements_conformite.length} avertissement(s) de conformité (non bloquants)</summary>
          <ul className="list-disc pl-6">{fiche.avertissements_conformite.map((a) => <li key={a}>{a}</li>)}</ul>
        </details>)}
      {message && (
        <div role="status" data-testid="message" className={`px-6 py-2 text-sm ${message.erreur ? "bg-red-100 text-red-800" : "bg-emerald-50 text-emerald-800"}`}>
          {message.texte}</div>)}

      {/* Corps : une ligne par champ */}
      <section className="flex-1 overflow-auto px-6 py-3 pb-40">
        <table className="w-full bg-white rounded shadow-sm text-sm">
          <thead className="text-left text-slate-500 border-b sticky top-0 bg-white z-10">
            <tr><th className="p-2 w-1"></th><th className="p-2">Date</th><th className="p-2">Champ</th>
              <th className="p-2">Valeur proposée</th><th className="p-2">Pourquoi c'est signalé</th>
              <th className="p-2">Voir</th><th className="p-2">Décision</th></tr>
          </thead>
          <tbody>
            {champs.map((c, i) => {
              const l = c.ligne != null ? lignes.get(`${c.bloc}:${c.ligne}`) : undefined;
              const sem = semaines.get(c.bloc);
              const codes = new Set(c.motifs.map((m) => m.code));
              const actif = i === index;
              return (
                <tr key={c.id} ref={(el) => { lignesRef.current[c.id] = el; }} data-testid={`champ-${c.code}`}
                    data-actif={actif || undefined} onClick={() => { setIndex(i); setMode(null); }}
                    className={`border-b align-top ${actif ? "bg-sky-50 outline-2 -outline-offset-2 outline-sky-500" : ""} ${c.decision ? "text-slate-500" : ""}`}>
                  <td className={`w-1 ${c.statut_auto === "rouge" ? "bg-red-500" : c.statut_auto === "orange" ? "bg-amber-400" : "bg-emerald-400"}`} />
                  <td className="p-2 whitespace-nowrap">{c.libelle_date ?? "—"}</td>
                  <td className="p-2 whitespace-nowrap">{c.libelle}</td>
                  <td className="p-2 font-mono whitespace-nowrap">
                    <span className={c.valeur_proposee == null ? "text-red-700 italic" : "text-slate-900 font-semibold"}>{libelleValeur(c.valeur_proposee)}</span>
                    {c.alternative && c.alternative !== c.valeur_proposee && <span className="text-slate-500"> ou {c.alternative}</span>}
                  </td>
                  <td className="p-2">
                    {c.pourquoi || <span className="text-slate-400">pré-validé</span>}
                    {codes.has("C2") && l && <span className={`transition-total ml-2 rounded px-1 text-xs ${l.c2 === "ok" ? "bg-emerald-100 text-emerald-800" : "bg-slate-100"}`}>
                      {l.c2 === "ok" ? "total du jour désormais cohérent ✓" : `jour : écrit ${heures(l.total_ecrit_minutes)}, calculé ${heures(l.duree_minutes)}`}</span>}
                    {codes.has("C3") && sem && <span className={`transition-total ml-2 rounded px-1 text-xs ${sem.c3 === "ok" ? "bg-emerald-100 text-emerald-800" : "bg-slate-100"}`}>
                      {sem.c3 === "ok" ? "total semaine désormais cohérent ✓" : `semaine : écrit ${sem.total_ecrit ?? "—"}, calculé ${sem.duree_calculee ?? "—"}`}</span>}
                  </td>
                  <td className="p-2">
                    <button aria-label={`Voir ${c.code}`} className="text-lg leading-none" title="Ouvrir le pop-up (Espace)"
                            onClick={(e) => { e.stopPropagation(); e.currentTarget.blur(); setIndex(i); setPopup(true); }}>👁</button>
                  </td>
                  <td className="p-2 min-w-72">
                    {c.decision && <div className="mb-1"><ResumeDecision champ={c} /></div>}
                    {actif && !popup && mode ? (
                      <Saisie champ={c} mode={mode} texte={texte} setTexte={setTexte} confirmer={confirmer} annuler={() => setMode(null)} />
                    ) : (
                      <div className="flex gap-1">
                        {(["valider", "refuser", "modifier"] as const).map((d) => (
                          <button key={d} disabled={verrouille || (d === "valider" && !c.validable)}
                                  onClick={(e) => { e.stopPropagation(); e.currentTarget.blur(); setIndex(i); if (d === "valider") { if (c.validable) envoyer(() => api.decider(c.id, "valider"), true); } else { setMode(d); setTexte(d === "modifier" ? (c.valeur_courante ?? c.alternative ?? "") : ""); } }}
                                  className={`rounded border px-2 py-0.5 text-xs disabled:opacity-30 ${d === "valider" ? "border-emerald-500 text-emerald-700" : d === "refuser" ? "border-red-400 text-red-700" : "border-sky-500 text-sky-700"}`}>
                            {d === "valider" ? "Valider" : d === "refuser" ? "Refuser" : "Modifier"}</button>))}
                      </div>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        {champs.length === 0 && <p className="p-4 text-slate-500">Aucune case à vérifier sur cette fiche.</p>}
      </section>

      {/* Pied de page : totaux recalculés en direct */}
      <footer data-testid="pied" className="fixed bottom-0 inset-x-0 bg-white border-t shadow-[0_-2px_8px_rgba(0,0,0,0.06)] px-6 py-2 z-20">
        <div className="flex flex-wrap items-center gap-2 text-sm">
          {totaux?.semaines.map((s) => (
            <div key={s.bloc} data-testid={`semaine-${s.bloc}`} data-c3={s.c3}
                 className={`transition-total rounded border px-2 py-1 ${s.c3 === "ok" ? "bg-emerald-100 border-emerald-400 text-emerald-900" : s.c3 === "echec" ? "bg-amber-100 border-amber-400 text-amber-900" : "bg-slate-50 border-slate-200 text-slate-600"}`}
                 title={s.c3 === "non_evaluable" ? (s.jours_non_calculables ? `${s.jours_non_calculables} jour(s) non calculable(s)` : "pas de total de semaine écrit") : ""}>
              <span className="font-medium">Sem. {s.bloc}</span> · calculé <b>{s.duree_calculee ?? "—"}</b>
              {s.total_ecrit != null && <> · écrit <b>{s.total_ecrit}</b></>}
              {s.c3 === "ok" ? " ✓" : s.c3 === "echec" ? " ✗" : s.jours_non_calculables ? ` (${s.jours_non_calculables} j. ?)` : ""}
            </div>))}
          <span className="flex-1" />
          <div data-testid="total-mois" className={`transition-total rounded px-3 py-1 font-semibold ${totaux?.mois_minutes != null ? "bg-slate-800 text-white" : "bg-slate-100 text-slate-600"}`}>
            Mois : {totaux?.mois ?? `— (${totaux?.jours_non_calculables} jour(s) non calculable(s))`}
          </div>
        </div>
        <div className="mt-1 text-xs text-slate-500 flex gap-3 flex-wrap">
          <span><kbd>Espace</kbd> pop-up</span><span><kbd>V</kbd> valider</span><span><kbd>R</kbd> refuser</span>
          <span><kbd>M</kbd> modifier</span><span><kbd>Entrée</kbd> confirmer / suivante</span>
          <span><kbd>↑</kbd><kbd>↓</kbd> case précédente / suivante</span><span><kbd>Ctrl</kbd>+<kbd>Z</kbd> annuler la dernière décision</span>
        </div>
      </footer>

      {popup && champ && (
        <Popup champ={champ} ligne={champ.ligne != null ? lignes.get(`${champ.bloc}:${champ.ligne}`) : undefined}
               pageId={fiche.page_id} position={position} reglages={reglages} setReglages={setReglages}
               mode={mode} texte={texte} setTexte={setTexte} decider={decider} confirmer={confirmer}
               annulerSaisie={() => setMode(null)} verrouille={verrouille}
               annulerDecision={() => envoyer(() => api.annuler(champ.id), false, "Décision annulée")}
               fermer={() => { setPopup(false); setMode(null); }} ouvrirPage={() => setPageEntiere(true)} />)}
      {pageEntiere && champ && <PageEntiere pageId={fiche.page_id} champ={champ} fermer={() => setPageEntiere(false)} />}
    </main>
  );
}
