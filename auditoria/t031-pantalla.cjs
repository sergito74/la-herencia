const { chromium } = require('../frontend/node_modules/playwright');
const assert = require('node:assert/strict');

async function main() {
  const ui = 'http://127.0.0.1:13139';
  const api = 'http://127.0.0.1:18139';
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({ serviceWorkers: 'block' });
    const llamadas = [];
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
      const responder = json => route.fulfill({ json, headers });
      if (url.pathname === '/api/auth/me') {
        return responder({ idUsuario: 1, usuario: 'audit', nombre: 'Auditoría', rol: 'Administrador' });
      }
      const ruta = '/api/tesoreria/excel/';
      if (req.method() !== 'POST' || !url.pathname.startsWith(ruta)) return route.abort();
      assert.match(req.postData(), /audit-t031\.xlsx/);
      llamadas.push(url.pathname.slice(ruta.length));
      if (url.pathname === ruta + 'previsualizar-confirmacion') {
        return responder({
          valido: true, medioDetectado: 'galicia', errores: [],
          resumen: { nuevos: 2, omitidosDuplicado: 1, omitidosIncompletos: 1, total: 4 },
          movimientosPrevisualizados: [],
        });
      }
      assert.equal(url.pathname, ruta + 'confirmar');
      return responder({
        valido: true, banco: 'galicia', idCarga: 71, insertados: 2,
        omitidosDuplicado: 1, omitidosIncompletos: 1,
      });
    });
    await page.goto(ui + '/finanzas/tesoreria');
    await page.getByRole('button', { name: 'Cargar extracto' }).click({ timeout: 45000 });
    await page.locator('input[type=file]').setInputFiles({
      name: 'audit-t031.xlsx', mimeType: 'application/octet-stream', buffer: Buffer.from('fixture UI'),
    });
    await page.getByText(/2 nuevos, 1 ya existentes, 1 incompletos \(de 4 filas\)/).waitFor();
    assert(llamadas.length > 0 && llamadas.every(op => op === 'previsualizar-confirmacion'));
    const vistasPrevias = llamadas.length;
    await page.getByRole('button', { name: 'Confirmar carga' }).click();
    await page.getByText(/2 movimientos insertados, 1 omitidos por ya existir/).waitFor();
    assert.deepEqual(llamadas.filter(op => op === 'confirmar'), ['confirmar']);
    console.log(`Pantalla real con API simulada: vista previa 2/1/1 (${vistasPrevias} POST), confirmación 2/1 (1 POST).`);
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
