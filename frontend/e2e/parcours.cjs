// Parcours de bout en bout de l'écran de validation (Playwright préinstallé, Chromium headless).
// Prérequis : serveur lancé sur URL (défaut http://127.0.0.1:8765) avec une base contenant
// les 2 fiches réelles de juillet 2026 (fiches 1 et 2) et la fiche synthétique (fiche 3).
const { chromium } = require("playwright");
const URL = process.env.URL ?? "http://127.0.0.1:8765";
const CAPTURES = process.env.CAPTURES ?? "e2e/captures";
const assert = (cond, msg) => { if (!cond) throw new Error("ÉCHEC : " + msg); console.log("  ok –", msg); };

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1400, height: 900 } });
  page.on("pageerror", (e) => { console.error("Erreur JS :", e.message); process.exitCode = 1; });
  await page.addInitScript(() => localStorage.setItem("utilisateur", "Hélène Test"));
  const restants = async () => Number(await page.getByTestId("restants").innerText());
  const actif = () => page.locator("tr[data-actif]").getAttribute("data-testid");

  console.log("Liste des fiches");
  await page.goto(URL + "/#liste");
  await page.getByTestId("fiche-1").waitFor();
  const ordre = await page.locator("tbody tr").evaluateAll((trs) => trs.map((t) => t.dataset.testid));
  assert(ordre.indexOf("fiche-3") < ordre.indexOf("fiche-1") && ordre.indexOf("fiche-1") < ordre.indexOf("fiche-2"),
         `tri orange, rouge, vert : ${ordre.join(", ")}`);
  await page.screenshot({ path: `${CAPTURES}/1_liste.png` });

  console.log("Fiche 1 (page 1, rouge)");
  await page.getByTestId("fiche-1").click();
  await page.getByTestId("compteur").waitFor();
  assert((await page.getByTestId("compteur").innerText()).includes("41 cases à vérifier sur 191"), "compteur 41 sur 191");
  const n0 = await restants();
  await page.screenshot({ path: `${CAPTURES}/2_validation.png` });

  await page.keyboard.press(" ");
  await page.getByTestId("popup").waitFor();
  await page.waitForFunction(() => [...document.querySelectorAll("[data-testid=popup] img")].every((i) => i.complete && i.naturalWidth > 0));
  assert(true, "Espace ouvre le pop-up, case et ligne chargées");
  // Aller à une case validable (valeur lue) pour tester V.
  for (let k = 0; k < 40 && await page.getByTestId("popup-valider").isDisabled(); k++) await page.keyboard.press("ArrowDown");
  await page.screenshot({ path: `${CAPTURES}/3_popup.png` });
  const avant = await actif();
  const t0 = Date.now();
  await page.keyboard.press("v");
  await page.waitForFunction((n) => Number(document.querySelector("[data-testid=restants]").textContent) === n - 1, n0);
  const dt = Date.now() - t0;
  assert(dt < 1000, `V valide, compteur et totaux recalculés en ${dt} ms (< 1 s)`);
  assert(await page.getByTestId("popup").isVisible(), "le pop-up reste ouvert");
  assert((await actif()) !== avant, `passage automatique à la case suivante (${avant} -> ${await actif()})`);

  const cibleM = await actif();
  await page.keyboard.press("m");
  await page.getByTestId("saisie-valeur").waitFor();
  await page.keyboard.press("Control+a");
  await page.keyboard.type("2575");
  await page.keyboard.press("Enter");
  await page.getByTestId("message").waitFor();
  assert((await page.getByTestId("message").innerText()).includes("Saisie refusée"), "masque HH:MM : 25:75 refusé");
  await page.getByTestId("saisie-valeur").fill("");
  await page.keyboard.type("1100");
  assert((await page.getByTestId("saisie-valeur").inputValue()) === "11:00", "masque : 1100 devient 11:00");
  await page.keyboard.press("Enter");
  await page.waitForFunction((n) => Number(document.querySelector("[data-testid=restants]").textContent) === n - 2, n0);
  assert((await page.getByTestId(cibleM).innerText()).includes("Modifié → 11:00"), `M + saisie + Entrée : ${cibleM} modifié`);

  const cibleR = await actif();
  await page.keyboard.press("r");
  await page.getByTestId("saisie-commentaire").waitFor();
  await page.keyboard.press("Enter");
  assert((await restants()) === n0 - 2, "refus sans commentaire impossible");
  await page.keyboard.type("illisible même sur la capture");
  await page.keyboard.press("Enter");
  await page.waitForFunction((n) => Number(document.querySelector("[data-testid=restants]").textContent) === n - 3, n0);
  assert((await page.getByTestId(cibleR).innerText()).includes("Refusé"), `R + commentaire : ${cibleR} refusé`);

  await page.keyboard.press("Control+z");
  await page.waitForFunction((n) => Number(document.querySelector("[data-testid=restants]").textContent) === n - 2, n0);
  assert(!(await page.getByTestId(cibleR).innerText()).includes("Refusé"), "Ctrl+Z annule le refus");
  await page.screenshot({ path: `${CAPTURES}/4_popup_apres_decisions.png` });

  await page.keyboard.press("Escape");
  assert(!(await page.getByTestId("popup").isVisible()), "Échap ferme le pop-up");
  const a1 = await actif(); await page.keyboard.press("ArrowDown"); const a2 = await actif();
  await page.keyboard.press("ArrowUp");
  assert(a1 !== a2 && (await actif()) === a1, "flèches bas / haut");
  await page.getByTestId("interrupteur").check();
  await page.waitForFunction(() => document.querySelectorAll("tbody tr").length === 191);
  assert(true, "interrupteur « Toute la fiche » : 191 champs");

  console.log("Fiche 3 (synthétique) : un total qui redevient cohérent passe au vert");
  await page.goto(URL + "/#fiche-3");
  await page.getByTestId("semaine-1").waitFor();
  assert((await page.getByTestId("semaine-1").getAttribute("data-c3")) === "non_evaluable", "semaine 1 non évaluable au départ");
  await page.getByTestId("champ-b1l3.matin_fin").click();
  await page.keyboard.press("m");
  await page.getByTestId("saisie-valeur").fill("12:00");
  await page.keyboard.press("Enter");
  await page.getByText("total du jour désormais cohérent ✓").first().waitFor();
  assert(true, "C2 : le total du jour 1er juillet devient cohérent");
  await page.getByTestId("champ-b1l5.aprem_fin").click();
  await page.keyboard.press("m");
  await page.getByTestId("saisie-valeur").fill("17:00");
  await page.keyboard.press("Enter");
  await page.waitForFunction(() => document.querySelector("[data-testid=semaine-1]").dataset.c3 === "ok");
  assert((await page.getByTestId("total-mois").innerText()).includes("15:00"), "C3 : semaine verte, mois = 15:00");
  await page.waitForTimeout(800);   // fin de la transition de couleur
  await page.screenshot({ path: `${CAPTURES}/5_totaux_verts.png` });

  console.log("Fiche 2 (verte) : validation complète");
  await page.goto(URL + "/#fiche-2");
  await page.getByTestId("compteur").waitFor();
  assert(await page.getByTestId("valider-fiche").isDisabled(), "« Valider la fiche » bloqué tant qu'il reste des cases");
  await page.keyboard.press(" ");
  await page.getByTestId("popup").waitFor();
  await page.keyboard.press("v");
  await page.waitForFunction(() => document.querySelector("[data-testid=restants]").textContent === "1");
  await page.keyboard.press("v");
  await page.waitForFunction(() => document.querySelector("[data-testid=restants]").textContent === "0");
  await page.keyboard.press("Escape");
  await page.getByTestId("valider-fiche").click();
  await page.getByText("Validée par Hélène Test").waitFor();
  assert(true, "fiche validée, auteur accentué tracé");

  await browser.close();
  console.log(process.exitCode ? "PARCOURS EN ÉCHEC" : "PARCOURS RÉUSSI");
})().catch((e) => { console.error(e.message); process.exit(1); });
