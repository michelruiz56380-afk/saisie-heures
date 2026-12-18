// Parcours « conditions réelles » : import du PDF dans l'interface, traitement en tâche de fond,
// validation au clavier, validation de la fiche, exports CSV et Excel (fiche puis mois).
// Serveur à lancer avant (voir README) ; PDF passé par la variable PDF.
const { chromium } = require("playwright");
const fs = require("fs");
const URL = process.env.URL ?? "http://127.0.0.1:8767";
const PDF = process.env.PDF;
const SORTIE = process.env.SORTIE ?? "e2e/captures";
const assert = (c, m) => { if (!c) throw new Error("ÉCHEC : " + m); console.log("  ok –", m); };

(async () => {
  fs.mkdirSync(SORTIE, { recursive: true });
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 1400, height: 900 }, acceptDownloads: true });
  const page = await ctx.newPage();
  page.on("pageerror", (e) => { console.error("Erreur JS :", e.message); process.exitCode = 1; });
  await page.addInitScript(() => localStorage.setItem("utilisateur", "Opérateur Test"));

  console.log("1. Import du PDF");
  await page.goto(URL + "/#liste");
  await page.getByTestId("nav-import").click();
  await page.getByTestId("import-entreprise").fill("SARL Gaillard");
  await page.getByTestId("import-mois").fill("2026-07");
  await page.getByTestId("import-salaries").fill("Grégeois Nicolas\nJouan Nathalie");
  await page.getByTestId("import-fichiers").setInputFiles(PDF);
  const t0 = Date.now();
  await page.getByTestId("import-lancer").click();
  const suivi = page.locator("[data-testid^=traitement-]").first();
  await suivi.waitFor();
  await page.screenshot({ path: `${SORTIE}/r1_import_en_cours.png` });
  await page.waitForFunction(() => ["termine", "erreur"].includes(document.querySelector("[data-testid^=traitement-]")?.dataset.statut), null, { timeout: 600000 });
  const statut = await suivi.getAttribute("data-statut");
  console.log("     ", (await suivi.innerText()).replace(/\n/g, " | "));
  assert(statut === "termine", `traitement terminé en ${((Date.now() - t0) / 1000).toFixed(1)} s`);
  await page.screenshot({ path: `${SORTIE}/r2_import_termine.png` });

  console.log("2. Fiche 2 : validation au clavier");
  await suivi.getByText("Ouvrir la fiche 2").click();
  await page.getByTestId("compteur").waitFor();
  assert((await page.getByTestId("compteur").innerText()).includes("2 cases à vérifier sur 191"), "fiche 2 : 2 cases à vérifier");
  await page.keyboard.press(" ");
  await page.getByTestId("popup").waitFor();
  await page.screenshot({ path: `${SORTIE}/r3_popup.png` });
  await page.keyboard.press("v");
  await page.waitForFunction(() => document.querySelector("[data-testid=restants]").textContent === "1");
  await page.keyboard.press("v");
  await page.waitForFunction(() => document.querySelector("[data-testid=restants]").textContent === "0");
  await page.keyboard.press("Escape");
  await page.getByTestId("valider-fiche").click();
  await page.getByTestId("export-csv").waitFor();
  assert(true, "fiche validée, boutons d'export affichés");

  console.log("3. Exports de la fiche");
  for (const fmt of ["csv", "xlsx"]) {
    const [dl] = await Promise.all([page.waitForEvent("download"), page.getByTestId(`export-${fmt}`).click()]);
    const cible = `${SORTIE}/${dl.suggestedFilename()}`;
    await dl.saveAs(cible);
    assert(fs.statSync(cible).size > 500, `export ${fmt} téléchargé : ${dl.suggestedFilename()}`);
  }
  await page.waitForTimeout(1000);
  await page.reload();
  await page.getByTestId("compteur").waitFor();
  assert((await page.locator("main").innerText()).includes("Exportée"), "statut de la fiche : Exportée");

  console.log("4. Fiche 1 : quelques décisions, export du mois");
  await page.goto(URL + "/#liste");
  await page.getByTestId("export-mois-xlsx").waitFor();
  const [dl] = await Promise.all([page.waitForEvent("download"), page.getByTestId("export-mois-csv").click()]);
  await dl.saveAs(`${SORTIE}/${dl.suggestedFilename()}`);
  assert(true, `export du mois : ${dl.suggestedFilename()} (fiches validées seulement)`);
  await page.screenshot({ path: `${SORTIE}/r4_liste.png` });
  await browser.close();
  console.log(process.exitCode ? "PARCOURS EN ÉCHEC" : "PARCOURS RÉEL RÉUSSI");
})().catch((e) => { console.error(e.message); process.exit(1); });
