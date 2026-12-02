const assert = require("node:assert/strict");
const { chromium } = require("../frontend/node_modules/playwright");

const ui = "http://127.0.0.1:15330";
const api = "http://127.0.0.1:18530";
const task = {
  idTarea: 1, tipoRecorrido: "trabajo", titulo: "Revisación de toros sintética",
  actividad: "Revisación de toros", subtipoTrabajo: "RevisiónToros", certeza: "tentativo",
  estado: "aprobada", alcance: "propia", cabezas: 24, responsable: "Prueba",
  ejercicio: 2027, fechaProgramada: "2027-06-10", atrasada: false,
};

async function verificar(browser, width, rol) {
  const page = await browser.newPage({ viewport: { width, height: 900 }, serviceWorkers: "block" });
  try {
    await page.route("**/*", async (route) => {
      const url = new URL(route.request().url());
      if (url.origin === ui && !url.pathname.startsWith("/api/")) return route.continue();
      if (url.origin !== api || route.request().method() !== "GET") return route.abort();

      let json = { items: [] };
      if (url.pathname === "/api/auth/me") json = { idUsuario: 1, usuario: "prueba", nombre: "Prueba", rol };
      if (url.pathname.endsWith("/establecimientos")) json = { items: [{ id: 10, nombre: "La Herencia" }] };
      if (url.pathname.endsWith("/sanidad/tablero")) {
        assert.equal(url.searchParams.get("idEstablecimiento"), "10");
        assert.equal(url.searchParams.get("ejercicio"), "2027");
        const items = url.searchParams.get("alcance") === "terceros" ? [] : [task];
        const meses = Array.from({ length: 12 }, (_, i) => ({ mes: i + 1, jornadas: i === 5 ? items : [] }));
        json = {
          ejercicio: 2027, modo: "calendario", hoy: "2027-06-01", porUbicar: [], avisos: [],
          panorama: { ahora: items, proximo: [], atrasado: [] },
          banda: items.length ? [{ actividad: task.actividad, meses }] : [],
        };
      }
      if (url.pathname.endsWith("/agenda/1")) json = { ...task, seguimientos: [], necesidades: [], eventos: [] };
      if (url.pathname.endsWith("/agenda")) json = { items: [task], recordatorios: [] };
      return route.fulfill({ json, headers: {
        "access-control-allow-origin": ui, "access-control-allow-credentials": "true",
      } });
    });

    await page.goto(ui + "/ganaderia/sanidad/tablero");
    await page.getByLabel("Año").selectOption("2027");
    const tarjeta = page.getByRole("button", { name: /Revisación de toros sintética/i }).first();
    await tarjeta.waitFor();
    await page.getByLabel("Hacienda").selectOption("terceros");
    await tarjeta.waitFor({ state: "hidden" });
    await page.getByLabel("Hacienda").selectOption("");
    await tarjeta.click();
    const link = page.getByRole("link", { name: rol === "Campo" ? "Registrar lo hecho" : "Ver en la agenda", exact: true });
    await link.waitFor();
    assert.equal(await link.getAttribute("href"), "/ganaderia/sanidad/agenda?tarea=1");
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
    await link.click();
    await page.getByRole("button", { name: "Reprogramar", exact: true }).waitFor(
      rol === "Campo" ? {} : { state: "hidden" },
    );
    if (rol === "Campo") await page.getByRole("button", { name: "Registrar realización", exact: true }).waitFor();
    else await page.getByText("Fecha programada:", { exact: true }).waitFor();
    assert.equal(await page.getByRole("button", { name: "Registrar realización", exact: true }).count(), rol === "Campo" ? 1 : 0);
    console.log(width, rol, "OK");
  } finally {
    await page.close();
  }
}

(async () => {
  const browser = await chromium.launch({ channel: "chrome" });
  try {
    await verificar(browser, 390, "Campo");
    await verificar(browser, 1280, "Veterinario");
  } finally {
    await browser.close();
  }
})().catch((error) => { console.error(error); process.exitCode = 1; });
