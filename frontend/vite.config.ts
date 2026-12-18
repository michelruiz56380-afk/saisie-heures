import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig(({ mode }) => ({
  base: "./",   // chemins relatifs : le build de démonstration se sert depuis n'importe quel dossier
  // Données de la démo (fiches fictives) : copiées seulement dans le build de démonstration.
  publicDir: mode === "demo" ? "demo-public" : false,
  plugins: [react(), tailwindcss()],
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
}));
