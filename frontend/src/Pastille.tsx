import type { Couleur } from "./types";

const STYLE: Record<Couleur, string> = {
  vert: "bg-emerald-100 text-emerald-800 border-emerald-300",
  orange: "bg-amber-100 text-amber-800 border-amber-300",
  rouge: "bg-red-100 text-red-800 border-red-300",
};
const POINT: Record<Couleur, string> = { vert: "bg-emerald-500", orange: "bg-amber-500", rouge: "bg-red-500" };
const LIBELLE: Record<Couleur, string> = { vert: "Pré-validé", orange: "À vérifier", rouge: "À corriger" };

export function Pastille({ couleur, texte }: { couleur: Couleur; texte?: string }) {
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-xs font-medium ${STYLE[couleur]}`}>
      <span className={`h-2 w-2 rounded-full ${POINT[couleur]}`} />
      {texte ?? LIBELLE[couleur]}
    </span>
  );
}
