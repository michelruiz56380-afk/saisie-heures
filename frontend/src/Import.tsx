import { useEffect, useRef, useState } from "react";
import { api, serveurSeul } from "./api";
import type { ConfigServeur, Controleur, Traitement } from "./types";

function moisPrecedent() {
  const d = new Date(); d.setDate(1); d.setMonth(d.getMonth() - 1);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
}

export default function Import() {
  const [fichiers, setFichiers] = useState<File[]>([]);
  const [mois, setMois] = useState(moisPrecedent());
  const [entreprise, setEntreprise] = useState(localStorage.getItem("entreprise") ?? "");
  const [salaries, setSalaries] = useState("");
  const [suivis, setSuivis] = useState<Traitement[]>([]);
  const [refus, setRefus] = useState<Traitement[]>([]);
  const [erreur, setErreur] = useState<string | null>(null);
  const [config, setConfig] = useState<ConfigServeur | null>(null);
  const [survol, setSurvol] = useState(false);
  const [envoi, setEnvoi] = useState(false);
  const entree = useRef<HTMLInputElement>(null);
  const [controleurs, setControleurs] = useState<Controleur[]>([]);
  const [controleur, setControleur] = useState(localStorage.getItem("import-controleur") ?? "");
  const [nouveau, setNouveau] = useState("");
  useEffect(() => { api.controleurs().then((l) => {
    setControleurs(l);
    setControleur((c) => (c && c !== "nouveau" && !l.some((k) => String(k.id) === c) ? "" : c));
  }).catch(() => {}); }, []);

  const rafraichir = () => serveurSeul.documents().then(setSuivis).catch((e) => setErreur(e.message));
  useEffect(() => { rafraichir(); serveurSeul.config().then(setConfig).catch(() => {}); }, []);
  const enCours = suivis.some((t) => t.statut === "en_attente" || t.statut === "en_cours");
  useEffect(() => {
    if (!enCours) return;
    const t = setInterval(rafraichir, 1000);
    return () => clearInterval(t);
  }, [enCours]);

  // Copie immédiate : la FileList est vidée juste après (pour pouvoir rechoisir le même fichier).
  const ajouter = (liste: FileList | null) => { const nv = Array.from(liste ?? []); setFichiers((f) => [...f, ...nv]); };
  const lancer = async () => {
    setErreur(null); setRefus([]);
    if (!fichiers.length) { setErreur("Ajoutez au moins un fichier."); return; }
    if (!/^\d{4}-\d{2}$/.test(mois)) { setErreur("Choisissez le mois des fiches."); return; }
    // Un nom par ligne : ligne 1 = page 1, etc. (rapprochement avec le référentiel : lot 3)
    const noms = Object.fromEntries(salaries.split("\n").map((n, i) => [String(i + 1), n.trim()]).filter(([, n]) => n));
    localStorage.setItem("entreprise", entreprise);
    setEnvoi(true);
    try {
      let kid: number | null = controleur && controleur !== "nouveau" ? Number(controleur) : null;
      if (controleur === "nouveau") {
        if (!nouveau.trim()) { setErreur("Saisissez le nom du nouveau contrôleur."); return; }
        const k = await api.creerControleur(nouveau);
        kid = k.id; setControleurs((l) => [...l.filter((x) => x.id !== k.id), k]); setControleur(String(k.id)); setNouveau("");
      }
      localStorage.setItem("import-controleur", kid == null ? "" : String(kid));
      const r = await serveurSeul.importer(fichiers, mois, entreprise, noms, kid);
      setRefus(r.filter((t) => t.statut === "refuse"));
      setFichiers([]);
      await rafraichir();
    } catch (e) { setErreur((e as Error).message); }
    finally { setEnvoi(false); }
  };

  return (
    <main className="p-6 max-w-5xl w-full mx-auto flex flex-col gap-5">
      <h1 className="text-xl font-semibold">Importer des fiches</h1>
      {config && config.lecteur === "api" && !config.cle_api && (
        <p className="bg-red-100 text-red-800 rounded px-3 py-2 text-sm">La clé de l'API Claude (ANTHROPIC_API_KEY) n'est pas définie sur le
          serveur : les imports échoueront. Arrêtez le serveur, définissez la clé, puis relancez-le.</p>)}
      {config && config.lecteur === "fichiers" && (
        <p className="bg-amber-100 text-amber-900 rounded px-3 py-2 text-sm">Mode « rejeu » : le serveur réutilise des lectures déjà
          enregistrées, sans appeler l'IA. Un document jamais lu finira en erreur.</p>)}
      <section className="grid md:grid-cols-3 gap-4 bg-white rounded shadow-sm p-4">
        <label className="flex flex-col text-sm gap-1 md:col-span-3">Contrôleur chargé de valider ces fiches
          <div className="flex gap-2">
            <select data-testid="import-controleur" className="border rounded px-2 py-1.5" value={controleur} onChange={(e) => setControleur(e.target.value)}>
              <option value="">— aucun (à affecter plus tard) —</option>
              {controleurs.map((k) => <option key={k.id} value={k.id}>{k.nom}</option>)}
              <option value="nouveau">+ nouveau contrôleur…</option>
            </select>
            {controleur === "nouveau" && <input data-testid="import-nouveau-controleur" className="border rounded px-2 py-1.5" placeholder="Nom du contrôleur"
                                                value={nouveau} onChange={(e) => setNouveau(e.target.value)} />}
          </div></label>
        <label className="flex flex-col text-sm gap-1">Entreprise
          <input data-testid="import-entreprise" className="border rounded px-2 py-1.5" value={entreprise} onChange={(e) => setEntreprise(e.target.value)} placeholder="ex. SARL Dupont" /></label>
        <label className="flex flex-col text-sm gap-1">Mois des fiches
          <input data-testid="import-mois" type="month" className="border rounded px-2 py-1.5" value={mois} onChange={(e) => setMois(e.target.value)} /></label>
        <label className="flex flex-col text-sm gap-1">Salariés, un nom par page (facultatif)
          <textarea data-testid="import-salaries" rows={3} className="border rounded px-2 py-1.5" value={salaries} onChange={(e) => setSalaries(e.target.value)}
                    placeholder={"page 1 : Nom Prénom\npage 2 : Nom Prénom"} /></label>
        <div onDragOver={(e) => { e.preventDefault(); setSurvol(true); }} onDragLeave={() => setSurvol(false)}
             onDrop={(e) => { e.preventDefault(); setSurvol(false); ajouter(e.dataTransfer.files); }}
             onClick={() => entree.current?.click()}
             className={`md:col-span-3 border-2 border-dashed rounded-lg p-8 text-center cursor-pointer ${survol ? "border-sky-500 bg-sky-50" : "border-slate-300"}`}>
          <p className="font-medium">Glissez-déposez les PDF ou photos ici, ou cliquez pour choisir</p>
          <p className="text-xs text-slate-500">PDF, JPG, PNG, TIFF · 40 Mo au plus par fichier · seules les zones d'horaires sont envoyées à l'IA</p>
          <input ref={entree} data-testid="import-fichiers" type="file" multiple accept=".pdf,.jpg,.jpeg,.png,.tif,.tiff" className="hidden"
                 onChange={(e) => { ajouter(e.target.files); e.target.value = ""; }} />
        </div>
        {fichiers.length > 0 && (
          <ul className="md:col-span-3 text-sm">{fichiers.map((f, i) => (
            <li key={i} className="flex gap-2">📄 {f.name} <span className="text-slate-400">{(f.size / 1024).toFixed(0)} Ko</span>
              <button className="text-red-600 text-xs" onClick={() => setFichiers((l) => l.filter((_, k) => k !== i))}>retirer</button></li>))}</ul>)}
        <div className="md:col-span-3 flex items-center gap-3">
          <button data-testid="import-lancer" disabled={envoi} onClick={lancer}
                  className="rounded bg-sky-700 text-white px-4 py-2 disabled:opacity-40">{envoi ? "Envoi…" : "Lancer le traitement"}</button>
          {erreur && <span className="text-red-700 text-sm">{erreur}</span>}
        </div>
        {refus.map((t, i) => <p key={i} className="md:col-span-3 text-sm text-red-700">✗ {t.message}</p>)}
      </section>

      <section>
        <h2 className="font-semibold mb-2">Traitements</h2>
        {suivis.length === 0 && <p className="text-sm text-slate-500">Aucun import pour l'instant.</p>}
        <ul className="flex flex-col gap-2">
          {suivis.map((t) => (
            <li key={t.id} data-testid={`traitement-${t.id}`} data-statut={t.statut} className="bg-white rounded shadow-sm p-3 text-sm">
              <div className="flex gap-3 items-center">
                <b className="flex-1">{t.fichier}</b>
                <span className="text-slate-500">{t.entreprise ?? ""} · {t.mois}{t.controleur ? ` · contrôleur : ${t.controleur}` : ""}</span>
                <span className={t.statut === "erreur" ? "text-red-700" : t.statut === "termine" ? "text-emerald-700" : "text-sky-700"}>
                  {{ en_attente: "en attente", en_cours: "en cours", termine: "terminé", erreur: "erreur", refuse: "refusé" }[t.statut]}</span>
              </div>
              {(t.statut === "en_cours" || t.statut === "en_attente") && (
                <div className="mt-2">
                  <div className="h-2 bg-slate-200 rounded"><div className="h-2 bg-sky-600 rounded transition-all" style={{ width: `${Math.round((t.progression ?? 0) * 100)}%` }} /></div>
                  <div className="text-xs text-slate-500 mt-1">{t.etape} · {Math.round((t.progression ?? 0) * 100)} %</div>
                </div>)}
              {t.message && <div className={`mt-1 ${t.statut === "erreur" ? "text-red-700" : "text-slate-600"}`}>{t.message}</div>}
              {t.fiches && t.fiches.length > 0 && (
                <div className="mt-1 flex gap-3">{t.fiches.map((id, i) => (
                  <a key={id} className="text-sky-700 underline" href={`#fiche-${id}`}>Ouvrir la fiche {i + 1}</a>))}</div>)}
            </li>))}
        </ul>
      </section>
    </main>
  );
}
