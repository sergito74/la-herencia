const assert = require("node:assert/strict");
const { chromium } = require("../frontend/node_modules/playwright");

const ui = "http://127.0.0.1:15330";
const api = "http://127.0.0.1:8000";
const agenda = "/ganaderia/sanidad/agenda";
const sanidad = "/ganaderia/sanidad";
const tarea = {
  idTarea: 1, tipoRecorrido: "aplicacion", titulo: "Aplicación sintética",
  actividad: "Aplicación sintética", certeza: "confirmado", estado: "aprobada",
  alcance: "propia", ejercicio: 2027, fechaProgramada: "2027-06-10",
  idEstablecimiento: 10, cabezas: 2, atrasada: false,
  seguimientos: [{ idSeguimiento: 9, estado: "pendiente", caravana: "Sintética" }],
};

async function verificar(browser, width) {
  const page = await browser.newPage({ viewport: { width, height: 900 }, serviceWorkers: "block" });
  const posts = [];
  let faltantes = false;
  try {
    await page.route("**/*", async (route) => {
      const url = new URL(route.request().url());
      if (url.origin === ui && !url.pathname.startsWith("/api/")) return route.continue();
      if (url.origin !== api && url.origin !== ui) return route.abort();
      const headers = {
        "access-control-allow-origin": ui, "access-control-allow-credentials": "true",
        "access-control-allow-methods": "GET, POST, OPTIONS",
        "access-control-allow-headers": "content-type",
      };
      const method = route.request().method();
      if (method === "OPTIONS") return route.fulfill({ status: 204, headers });
      if (method !== "GET") {
        posts.push({ path: url.pathname, data: route.request().postDataJSON() });
        if (url.pathname.endsWith("/aplicaciones")) {
          const detail = faltantes
            ? { mensaje: "Faltan dosis", faltantes: ["Producto sintético"] }
            : { mensaje: "Configuración sintética inválida" };
          return route.fulfill({ status: 409, json: { detail }, headers });
        }
        return route.fulfill({ json: {}, headers });
      }

      let json = { items: [] };
      if (url.pathname === "/api/auth/me") {
        json = { idUsuario: 1, usuario: "prueba", nombre: "Prueba", rol: "Campo" };
      }
      if (url.pathname.endsWith("/establecimientos")) json = { items: [{ id: 10, nombre: "La Herencia" }] };
      if (url.pathname.endsWith("/categorias")) json = { items: [{ id: 3, nombre: "Vacas" }] };
      if (url.pathname.endsWith("/frascos")) {
        json = { items: [{ idFrasco: 2, producto: "Producto sintético", serie: "S-1",
          dosisDisponibles: 10, vencimiento: "2028-01-01" }] };
      }
      if (url.pathname.endsWith("/avisos")) json = { avisos: [] };
      if (url.pathname.endsWith("/agenda")) json = { items: [tarea], recordatorios: [] };
      if (url.pathname.endsWith("/agenda/1")) json = tarea;
      if (url.pathname.endsWith("/jornadas/8")) {
        json = { idJornada: 8, tareas: [{ idJornadaTarea: 1, titulo: tarea.titulo },
          { idJornadaTarea: 2, titulo: "Segunda intervención sintética" }], ejecuciones: [], actas: [] };
      }
      if (url.pathname.endsWith("/sanidad/tablero")) {
        const jornada = { ...tarea, idJornada: 8, tipo: "jornada" };
        json = { ejercicio: 2027, modo: "calendario", hoy: "2027-06-01", porUbicar: [], avisos: [],
          panorama: { ahora: [jornada], proximo: [], atrasado: [] }, banda: [] };
      }
      return route.fulfill({ json, headers });
    });

    await page.goto(ui + agenda);
    await page.getByRole("button", { name: /Aplicación sintética/ }).first().click();
    const inicioCancelar = performance.now();
    page.once("dialog", (dialog) => dialog.dismiss());
    await Promise.all([
      page.waitForResponse((response) => response.url().endsWith("/seguimientos/9/cerrar") && response.request().method() === "POST"),
      page.getByRole("button", { name: "Cerrar seguimiento", exact: true }).click(),
    ]);
    assert.equal(posts.at(-1).data.motivo, null);
    const cancelarMs = Math.round(performance.now() - inicioCancelar);

    await page.goto(ui + sanidad);
    await page.getByRole("tab", { name: "Aplicaciones" }).click();
    await page.getByRole("button", { name: "Registrar aplicación" }).click();
    await page.getByLabel("Categoría").selectOption("3");
    await page.getByLabel("Cabezas").fill("2");
    await page.getByLabel("Cabezas").press("Tab");
    const inicioError = performance.now();
    await page.getByRole("button", { name: "Registrar", exact: true }).click();
    await page.getByText(/Configuración sintética inválida.*Confirmá/).waitFor();
    const errorMs = Math.round(performance.now() - inicioError);
    await Promise.all([
      page.waitForResponse((response) => response.url().endsWith("/aplicaciones") && response.request().method() === "POST" && response.request().postDataJSON()?.confirmar),
      page.getByRole("button", { name: "Confirmar y registrar", exact: true }).click(),
    ]);
    assert.equal(posts.filter((post) => post.path.endsWith("/aplicaciones")).length, 2);
    faltantes = true;
    await page.getByLabel("Cabezas").fill("3");
    await page.getByLabel("Cabezas").press("Tab");
    await page.getByRole("button", { name: "Registrar", exact: true }).click();
    await page.getByText(/Faltan dosis.*Confirmá/).waitFor();

    await page.goto(ui + sanidad + "/tablero");
    await page.getByLabel("Año").selectOption("2027");
    const inicioJornada = performance.now();
    await page.getByRole("button", { name: /Aplicación sintética/ }).first().click();
    await page.getByText("Segunda intervención sintética").waitFor();
    const link = page.getByRole("link", { name: "Registrar lo hecho", exact: true });
    assert.equal(await link.getAttribute("href"), agenda + "?tarea=1");
    await link.click();
    await page.getByRole("button", { name: "Registrar realización", exact: true }).click();
    await page.getByText(/Producto sintético/).first().waitFor();
    const jornadaMs = Math.round(performance.now() - inicioJornada);

    console.log(JSON.stringify({ width, cancelarMs, errorMs, jornadaMs,
      cancelacionEnvioPost: true, reintentoConfiguracion: true, cierreIndividualDesdeJornada: true }));
  } finally {
    await page.close();
  }
}

(async () => {
  const browser = await chromium.launch({ channel: "chrome" });
  try {
    for (const width of [390, 1280]) await verificar(browser, width);
  } finally {
    await browser.close();
  }
})().catch((error) => { console.error(error); process.exitCode = 1; });
