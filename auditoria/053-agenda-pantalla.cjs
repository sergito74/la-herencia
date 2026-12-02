const assert = require("node:assert/strict");
const { chromium } = require("../frontend/node_modules/playwright");

const ui = "http://127.0.0.1:15330";
const api = "http://127.0.0.1:18530";
const tarea = {
  idTarea: 1, tipoRecorrido: "trabajo", subtipoTrabajo: "RevisiónToros",
  titulo: "Revisación sintética", alcance: "propia", ejercicio: 2027,
  fechaProgramada: "2027-06-10", responsable: "Miguel", cabezas: 2,
  estado: "prevista", atrasada: false, identificacionElectronica: false,
};

(async () => {
  const browser = await chromium.launch({ channel: "chrome" });
  try {
    for (const rol of ["Campo", "Veterinario", "Administrador"]) {
      const page = await browser.newPage({ viewport: { width: 390, height: 900 }, serviceWorkers: "block" });
      const ejercicios = [];
      await page.route("**/*", async route => {
        const url = new URL(route.request().url());
        if (url.origin === ui && !url.pathname.startsWith("/api/")) return route.continue();
        if (url.origin !== api) return route.abort();
        const headers = { "access-control-allow-origin": ui, "access-control-allow-credentials": "true" };
        if (url.pathname === "/api/auth/me") {
          return route.fulfill({ json: { idUsuario: 1, usuario: "prueba", nombre: "Prueba", rol }, headers });
        }
        if (url.pathname === "/api/ganaderia/agenda") {
          const ejercicio = url.searchParams.get("ejercicio");
          ejercicios.push(ejercicio);
          return route.fulfill({ json: { items: ejercicio === "2027" ? [tarea] : [],
                                        recordatorios: ejercicio === "2027" ? [tarea] : [] }, headers });
        }
        if (url.pathname === "/api/ganaderia/agenda/1") return route.fulfill({ json: tarea, headers });
        return route.fulfill({ json: { items: [] }, headers });
      });
      await page.goto(ui + "/ganaderia/sanidad/agenda");
      const selector = page.getByLabel('Ejercicio');
      if (await selector.count()) await selector.selectOption('2027');
      const tarjeta = page.getByRole("button", { name: /Revisación sintética.*Trabajo veterinario/ });
      await tarjeta.waitFor({ timeout: 45000 });
      assert(ejercicios.includes("2027"), "La agenda debe poder abrir el ejercicio 2027.");
      assert.equal(await page.getByRole("button", { name: "Nueva tarea" }).count(), rol === "Veterinario" ? 0 : 1);
      await tarjeta.click();
      await page.getByText("Fecha programada:", { exact: true }).waitFor();
      assert.equal(await page.getByRole("button", { name: "Validar", exact: true }).count(),
                   rol === "Campo" ? 0 : 1);
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      await page.close();
    }
    const page = await browser.newPage({ viewport: { width: 390, height: 900 }, serviceWorkers: "block" });
    const aplicacion = { ...tarea, idTarea: 2, tipoRecorrido: "aplicacion", subtipoTrabajo: null,
      titulo: "Aplicación sintética", estado: "aprobada", idEstablecimiento: 1 };
    const campania = { ...tarea, idTarea: 3, tipoRecorrido: "campania", subtipoTrabajo: null,
      titulo: "Campaña sintética", estado: "aprobada", idEstablecimiento: 1 };
    await page.route("**/*", async route => {
      const url = new URL(route.request().url());
      if (url.origin === ui && !url.pathname.startsWith("/api/")) return route.continue();
      if (url.origin !== api) return route.abort();
      const headers = { "access-control-allow-origin": ui, "access-control-allow-credentials": "true" };
      const respuestas = {
        "/api/auth/me": { idUsuario: 1, usuario: "prueba", nombre: "Prueba", rol: "Campo" },
        "/api/ganaderia/agenda": { items: [aplicacion, campania], recordatorios: [] },
        "/api/ganaderia/agenda/2": aplicacion,
        "/api/ganaderia/agenda/3": campania,
        "/api/ganaderia/sanidad/actas": { items: [{ idActa: 5, idEstablecimiento: 1, fecha: "2027-06-17",
          respaldo: "Acta de prueba", cabezas: 2, anulado: false }] },
      };
      return route.fulfill({ json: respuestas[url.pathname] ?? { items: [] }, headers });
    });
    await page.goto(ui + "/ganaderia/sanidad/agenda");
    await page.getByRole("button", { name: /Campaña sintética/ }).click();
    await page.getByRole("button", { name: "Registrar realización" }).click();
    await page.getByLabel("Acta registrada").selectOption("5");
    await page.getByText(/Fecha efectiva según el acta/).waitFor();
    await page.getByLabel("Inicio de la ventana oficial").waitFor();
    await page.goto(ui + "/ganaderia/sanidad/agenda");
    await page.getByRole("button", { name: /Aplicación sintética/ }).click();
    await page.getByRole("button", { name: "Registrar realización" }).click();
    await page.getByText(/No hay frascos cargados todavía/).waitFor();
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    console.log("Agenda 053: ejercicio, acciones por rol y diálogos de campaña y aplicación comprobados a 390 px.");
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
