const { chromium } = require('../frontend/node_modules/playwright');
const assert = require('node:assert/strict');

const ui = 'http://127.0.0.1:13180';
const api = 'http://127.0.0.1:18171';
const solicitudes = [];

async function main() {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({ serviceWorkers: 'block', viewport: { width: 360, height: 800 } });
    await page.route('**/*', async route => {
      const url = new URL(route.request().url());
      if (url.origin === ui && !url.pathname.startsWith('/api/')) return route.continue();
      if (url.origin !== api) return route.abort();
      const enviar = (json, status = 200) => route.fulfill({
        json, status, headers: { 'access-control-allow-origin': ui, 'access-control-allow-credentials': 'true' },
      });
      if (url.pathname === '/api/auth/me') return enviar({ idUsuario: 1, usuario: 'audit', rol: 'Lectura' });
      if (url.pathname === '/api/ganaderia/resultado') return enviar({ filas: [] });
      if (url.pathname !== '/api/ganaderia/conciliacion-flujo') return route.abort();
      const ejercicio = url.searchParams.get('ejercicio');
      const moneda = url.searchParams.get('moneda');
      solicitudes.push({ ejercicio, moneda });
      const anio = Number(ejercicio?.split('/')[0]);
      if (moneda === 'USD') return enviar({ detail: 'Fallo sintético' }, 422);
      return enviar({
        ejercicio: `${anio}/${String(anio + 1).slice(-2)}`, anio, moneda,
        desde: `${anio}-04-01`, hasta: `${anio + 1}-03-31`, valuacion: 'confirmada',
        partidas: [{ concepto: 'Resultado ganadero sintético', importe: 815, origen: 'Origen de prueba' }],
        flujoEsperado: 815, flujoCentro: 790, diferencia: 25, aproximado: true,
        avisos: [],
      });
    });
    await page.goto(ui + '/ganaderia/resultado');
    await page.getByRole('radio', { name: 'Conciliación con el flujo' }).click();
    await page.getByRole('row', { name: /Resultado ganadero sintético/ }).waitFor();
    await page.getByRole('row', { name: /Diferencia sin ajuste/ }).getByText(/25/).waitFor();
    await page.getByText('Valuación al cierre confirmada').waitFor();
    const ejercicio = page.getByRole('combobox', { name: 'Ejercicio' });
    const anterior = String(Number(await ejercicio.inputValue()) - 1);
    await Promise.all([
      page.waitForResponse(r => r.url().startsWith(api + '/api/ganaderia/conciliacion-flujo?')),
      ejercicio.selectOption(anterior),
    ]);
    assert.equal(solicitudes.at(-1).ejercicio.split('/')[0], anterior);
    assert.equal(solicitudes.at(-1).moneda, 'ARS');
    await page.getByRole('radio', { name: 'us$' }).click();
    await page.getByText('No se pudo armar la conciliación con el flujo de caja.').waitFor();
    assert.equal(solicitudes.at(-1).moneda, 'USD');
    console.log('Conciliación: diferencia visible, cambio de ejercicio y moneda, y estado de error en Chromium.');
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
