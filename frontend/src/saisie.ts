// Masque de saisie (« Modifier ») et contrôle côté interface. Le serveur revalide toujours.
export const HORAIRES = ["matin_debut", "matin_fin", "aprem_debut", "aprem_fin"];
export const DUREES = ["total_jour", "total_semaine"];

export function masquer(type: string, texte: string): string {
  if (/^[a-zA-Zé]/.test(texte)) return texte.replace(/[^a-zA-Zé]/g, "").slice(0, 5);   // Repos / Vide
  if (type === "date") return texte.replace(/\D/g, "").slice(0, 2);
  if (DUREES.includes(type)) return texte.replace(/[^\d:,]/g, "").slice(0, 6);
  // Heure HH:MM : « 0830 » devient « 08:30 » au fil de la frappe ; « 8:30 » est aussi accepté.
  let s = texte.replace(/[^\d:]/g, "");
  if (!s.includes(":") && s.length >= 3) s = `${s.slice(0, 2)}:${s.slice(2)}`;
  return s.slice(0, 5);
}

export function erreurSaisie(type: string, s: string): string | null {
  const t = s.trim();
  if (!t) return "valeur à saisir";
  if (/^vide$/i.test(t)) return null;
  if (/^repos$/i.test(t)) return type === "date" ? "une date ne peut pas valoir « Repos »" : null;
  if (type === "date") return /^([1-9]|[12]\d|3[01]|0[1-9])$/.test(t) ? null : "jour du mois attendu (1 à 31)";
  if (DUREES.includes(type)) return /^\d{1,3}(:[0-5]\d|,\d{1,2})?$/.test(t) ? null : "durée attendue : H:MM (ex. 7:30)";
  return /^([01]?\d|2[0-3]):[0-5]\d$/.test(t) ? null : "heure attendue : HH:MM (00:00 à 23:59)";
}

export const placeholder = (type: string) =>
  type === "date" ? "jour (1-31)" : DUREES.includes(type) ? "H:MM" : "HH:MM";
