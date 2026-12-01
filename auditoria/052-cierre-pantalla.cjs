const { chromium } = require('../frontend/node_modules/playwright');
const assert = require('node:assert/strict');

const ui = 'http://127.0.0.1:13152';
const api = 'http://127.0.0.1:18152';
const attachment = process.env.AUDIT_052_ADJUNTO === '1';

async function main() {
  const browser = await chromium.launch();
  try {
    for (const role of ['Administrador', 'Lectura']) {
      const page = await browser.newPage({ serviceWorkers: 'block' });
      let state = null;
      const calls = [];
      await page.route('**/*', async route => {
        const req = route.request();
        const url = new URL(req.url());
        if (url.origin === ui && !url.pathname.startsWith('/api/')) return route.continue();
        if (url.origin !== api) return route.abort();
        const headers = {
          'access-control-allow-origin': ui, 'access-control-allow-credentials': 'true',
          'access-control-allow-methods': 'GET,POST,PUT,OPTIONS',
          'access-control-allow-headers': req.headers()['access-control-request-headers'] || 'content-type',
        };
        if (req.method() === 'OPTIONS') return route.fulfill({ status: 204, headers });
        const respond = (json, status = 200) => route.fulfill({ json, headers, status });
        if (url.pathname === '/api/auth/me') return respond({ idUsuario: 1, usuario: 'audit', rol: role });
        const match = url.pathname.match(/^\/api\/ganaderia\/cierre\/(\d+)(.*)$/);
        if (!match) return route.abort();
        const [, year, action] = match;
        calls.push([req.method(), action]);
        if (!action) return respond({ fechaCierre: `${+year + 1}-03-31`, huellaStock: 'audit-stock',
          vigente: state, faltanPrecios: [], avisos: [], valorBruto: 1234567.89, valorNeto: 1200000,
          valorUSD: 1000, pctGastosVenta: .0393, produccionUSD: 500, tenenciaUSD: 200,
          categorias: [{ idCategoria: 12345, categoria: 'Vacas', cabezas: 1000, kgCab: 355.5,
            precioKg: 1234.56, fuente: 'Cañuelas', fechaDato: '2026-03-31', valorNeto: 1200000, valorUSD: 1000 },
          ...(attachment ? [{ idCategoria: 12346, categoria: 'Toros', cabezas: 1, kgCab: 500, precioKg: 400 }] : [])],
        });
        if (action === '/precios/leer') return respond({ leidos: [], conservadosManuales: 0,
          noLeidos: [{ categoria: 'Terneras', mensaje: 'No se pudo leer el precio.' }] });
        if (action === '/precios/12345') {
          if (attachment) {
            assert.match(req.headers()['content-type'], /^multipart\/form-data/);
            assert.match(req.postData(), /Control sintético/);
          } else assert.equal(req.postDataJSON().motivo, 'Control sintético');
          return respond({ ok: true });
        }
        if (attachment && action === '/precios/12346') {
          assert.match(req.postData(), /name="respaldo"; filename="respaldo\.pdf"/);
          return respond({ ok: true });
        }
        if (action === '/confirmar') {
          assert.equal(req.postDataJSON().huellaStock, 'audit-stock');
          state = { estado: 'Confirmada', valor: 1200000, origen: 'Calculada' };
          return respond({ idValuacion: 1, estado: 'Confirmada' });
        }
        return route.abort();
      });
      await page.goto(ui + '/ganaderia/cierre');
      await page.getByRole('heading', { name: 'Valuación al cierre' }).waitFor({ timeout: 45000 });
      await page.getByText(/1\.234\.567,89/).waitFor();
      await page.getByText('3,93 %').waitFor();
      await page.getByText('Vacas', { exact: true }).waitFor();
      assert.doesNotMatch(await page.locator('body').innerText(), /audit-stock|12345|HuellaStock|IdCategoria/);
      if (role === 'Administrador') {
        await page.getByRole('button', { name: 'Leer precios' }).click();
        await page.getByText(/Terneras: No se pudo leer/).waitFor();
        await page.getByRole('row', { name: /Vacas/ }).getByRole('button', { name: 'Corregir precio' }).click();
        assert.equal(await page.locator('input[type=file]').count(), attachment ? 1 : 0);
        if (attachment) assert(await page.getByRole('button', { name: 'Guardar' }).isDisabled());
        await page.getByPlaceholder('Por qué se cambia el precio leído').fill('Control sintético');
        await page.getByRole('button', { name: 'Guardar' }).click();
        await page.getByPlaceholder('Por qué se cambia el precio leído').waitFor({ state: 'hidden' });
        if (attachment) {
          await page.getByRole('row', { name: /Toros/ }).getByRole('button', { name: 'Corregir precio' }).click();
          assert(await page.getByRole('button', { name: 'Guardar' }).isDisabled());
          await page.locator('input[type=file]').setInputFiles({ name: 'respaldo.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF audit') });
          await page.getByRole('button', { name: 'Guardar' }).click();
          await page.locator('input[type=file]').waitFor({ state: 'hidden' });
        }
        await page.getByRole('button', { name: 'Confirmar valuación' }).click();
        await page.getByText('Valuación confirmada.').waitFor();
        assert.deepEqual(calls.filter(([method]) => method !== 'GET'), [
          ['POST', '/precios/leer'], ['PUT', '/precios/12345'],
          ...(attachment ? [['PUT', '/precios/12346']] : []), ['POST', '/confirmar'],
        ]);
      } else {
        assert.equal(await page.getByRole('button', { name: /Leer precios|Corregir precio|Confirmar valuación/ }).count(), 0);
        assert(calls.every(([method]) => method === 'GET'));
      }
      await page.close();
    }
    console.log(`Pantalla 052: formatos locales, permisos y flujo admin. Respaldo manual ${attachment ? 'enviado' : 'ausente'}.`);
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
