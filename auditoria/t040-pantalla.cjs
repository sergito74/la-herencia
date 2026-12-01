const { chromium } = require('../frontend/node_modules/playwright');
const assert = require('node:assert/strict');

async function main() {
  const ui = process.env.T040_UI_URL || 'http://127.0.0.1:13139';
  const api = 'http://127.0.0.1:18139';
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({ serviceWorkers: 'block' });
    const calls = [];
    const result = {
      banco: 'Galicia', yaCargados: 1, nuevos: [{ fecha: '2026-11-26',
        descripcion: 'Movimiento sintético', importe: -100, saldo: 1000,
        contacto: 'Contacto sintético', sinContacto: false, fundamento: 'Evidencia insuficiente' }],
    };
    await page.route('**/*', async route => {
      const req = route.request();
      const url = new URL(req.url());
      if (url.origin === ui && !url.pathname.startsWith('/api/')) return route.continue();
      if (url.origin !== api) return route.abort();
      const headers = {
        'access-control-allow-origin': ui,
        'access-control-allow-credentials': 'true',
        'access-control-allow-methods': 'GET,POST,OPTIONS',
        'access-control-allow-headers': req.headers()['access-control-request-headers'] || 'content-type',
      };
      if (req.method() === 'OPTIONS') return route.fulfill({ status: 204, headers });
      const respond = json => route.fulfill({ json, headers });
      if (url.pathname === '/api/auth/me') return respond({ idUsuario: 1, usuario: 'audit', rol: 'Administrador' });
      if (req.method() !== 'POST') return route.abort();
      calls.push(url.pathname);
      switch (url.pathname) {
        case '/api/tesoreria/excel/previsualizar-confirmacion':
          return respond({ valido: true, medioDetectado: 'galicia', errores: [], movimientosPrevisualizados: [],
            resumen: { nuevos: 2, omitidosDuplicado: 1, omitidosIncompletos: 1, total: 4 } });
        case '/api/tesoreria/excel/confirmar':
          return respond({ valido: true, banco: 'galicia', idCarga: 71, insertados: 2,
            omitidosDuplicado: 1, omitidosIncompletos: 1, reprocesado: false });
        case '/api/tesoreria/extractos-pdf/previsualizar':
          return respond(result);
        case '/api/tesoreria/extractos-pdf/confirmar':
          return respond({ ...result, idCarga: 72, grabados: 1, canjesVinculados: 0,
            reprocesado: calls.filter(path => path.endsWith('extractos-pdf/confirmar')).length > 1 });
        default: return route.abort();
      }
    });
    await page.goto(ui + '/finanzas/tesoreria');
    await page.getByRole('button', { name: 'Cargar extracto' }).click({ timeout: 45000 });
    const upload = name => page.locator('input[type=file]').first().setInputFiles({
      name, mimeType: 'application/octet-stream', buffer: Buffer.from('fixture UI'),
    });
    await upload('t040.xlsx');
    await page.getByText(/2 nuevos, 1 ya existentes, 1 incompletos/).waitFor();
    await page.getByText(/desde el Excel del banco/).waitFor();
    await page.getByRole('button', { name: 'Confirmar carga' }).click();
    await page.getByText(/2 movimientos insertados, 1 omitidos por ya existir/).waitFor();
    await upload('t040.pdf');
    await page.getByText(/1 movimientos nuevos, 1 ya estaban cargados/).waitFor();
    await page.getByText(/desde el PDF del resumen/).waitFor();
    // Vista previa (antes de confirmar): texto de futuro.
    await page.getByText(/Se cargará igual: no se podrá confirmar si ya estaba/).waitFor();
    await page.getByRole('button', { name: 'Confirmar carga' }).click();
    await page.getByText(/se cargaron 1 movimientos de Galicia/).waitFor();
    // Resultado (después de confirmar): texto de hecho consumado.
    await page.getByText(/Se cargó igual: no se pudo confirmar si ya estaba/).waitFor();
    await upload('t040-renombrado.pdf');
    await page.getByRole('button', { name: 'Confirmar carga' }).click();
    await page.getByText(/Este resumen ya se había cargado antes/).waitFor();
    assert.equal(calls.filter(path => path.endsWith('/confirmar')).length, 3);
    console.log('Excel y PDF: vistas previas, confirmaciones y aviso de reintento PDF comprobados.');
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
