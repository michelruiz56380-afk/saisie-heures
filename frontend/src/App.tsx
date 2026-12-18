import { useEffect, useState } from "react";
import Import from "./Import";
import ListeFiches from "./ListeFiches";
import Validation from "./Validation";
import { DEMO, serveurSeul, utilisateur } from "./api";
import { reinitialiser } from "./demo";

function routeCourante() {
  const m = location.hash.match(/^#fiche-(\d+)$/);
  if (m) return { ecran: "fiche" as const, id: Number(m[1]) };
  return location.hash === "#import" && !DEMO ? { ecran: "import" as const } : { ecran: "liste" as const };
}

export default function App() {
  const [route, setRoute] = useState(routeCourante());
  const [nom, setNom] = useState(utilisateur.lire());
  const [connecte, setConnecte] = useState(false);
  useEffect(() => {
    if (DEMO) return;
    serveurSeul.moi().then((m) => {
      if (m.authentification && m.nom) { setConnecte(true); setNom(m.nom); utilisateur.ecrire(m.nom); }
    }).catch(() => {});
  }, []);
  useEffect(() => {
    const f = () => setRoute(routeCourante());
    window.addEventListener("hashchange", f);
    return () => window.removeEventListener("hashchange", f);
  }, []);
  return (
    <div className="min-h-screen flex flex-col">
      <header className="bg-slate-800 text-white px-4 py-2 flex items-center gap-4 text-sm">
        <a href="#liste" className="font-semibold">Fiches d'heures · validation</a>
        <a href="#liste" className="text-slate-300 hover:text-white">Liste</a>
        {!DEMO && <a href="#import" data-testid="nav-import" className="text-slate-300 hover:text-white">Importer</a>}
        <span className="flex-1" />
        {connecte ? <span data-testid="compte" className="text-slate-200">Connecté : <b>{nom}</b></span> : (
        <label className="flex items-center gap-2">
          <span className="text-slate-300">Opérateur</span>
          <input
            aria-label="Nom de l'opérateur"
            className="rounded px-2 py-0.5 bg-white text-slate-900 w-44"
            placeholder="votre nom (journal)"
            value={nom}
            onChange={(e) => { setNom(e.target.value); utilisateur.ecrire(e.target.value); }}
          />
        </label>)}
      </header>
      {DEMO && (
        <div className="bg-amber-100 text-amber-950 text-sm px-4 py-1.5 flex flex-wrap gap-x-4 items-center border-b border-amber-300">
          <b>Version de test</b>
          <span>Données pseudonymisées (noms remplacés, en-têtes et signatures masqués). Vos décisions restent
            dans votre navigateur ; rien n'est envoyé.</span>
          <button className="underline" onClick={() => { reinitialiser(); location.hash = "liste"; location.reload(); }}>
            Réinitialiser la démo</button>
        </div>)}
      {route.ecran === "liste" ? <ListeFiches /> : route.ecran === "import" ? <Import />
        : <Validation key={route.id} ficheId={route.id} />}
    </div>
  );
}
