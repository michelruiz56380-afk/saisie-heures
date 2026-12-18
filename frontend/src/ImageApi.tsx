import { useEffect, useState } from "react";
import { urlImage } from "./api";

type Props = { type: "case" | "contexte" | "page"; champId: number; pageId: number } &
  Omit<React.ImgHTMLAttributes<HTMLImageElement>, "src">;

/** Image servie par l'API (ou recadrée dans le navigateur en mode démonstration). */
export default function ImageApi({ type, champId, pageId, ...reste }: Props) {
  const [src, setSrc] = useState<string | null>(null);
  useEffect(() => {
    let actif = true;
    setSrc(null);
    urlImage(type, champId, pageId).then((u) => actif && setSrc(u));
    return () => { actif = false; };
  }, [type, champId, pageId]);
  if (!src) return <div className="text-xs text-slate-400 p-4">chargement de l'image…</div>;
  return <img key={`${type}${champId}`} src={src} {...reste} />;
}
