const { chromium } = require('../frontend/node_modules/playwright');
const assert = require('node:assert/strict');

const ui = `http://127.0.0.1:${Number(process.env.AUDIT_052_UI_PORT || 13170)}`;
const api = `http://127.0.0.1:${Number(process.env.AUDIT_052_API_PORT || 18170)}`;
const base = '/api/ventas-hacienda';
const desconocida = process.env.AUDIT_052_CARENCIA_DESCONOCIDA === '1';
const textoAviso = desconocida
  ? 'Vacas con una aplicación sanitaria sin plazo de retiro registrado.'
  : 'Vacas en período de retiro hasta el 11 de noviembre.';
const venta = { idVenta: 17, idConsignatario: 1, consignatario: 'Consignatario de prueba',
  idEstablecimiento: 1, idTipoDocumento: 1, numeroDocumento: 'AUD-001', fecha: '2026-11-02',
  motivoCarencia: 'Motivo histórico', importeTotal: 400, warnings: [], vencimientos: [], lineas: [{ idDetalleVenta: 15, idComprador: 2,
    comprador: 'Comprador de prueba', idTipoProducto: 6, cantidad: 4, unidadMedida: 'Cabezas',
    pesoTotal: 1200, precioUnitarioA: 100, precioUnitarioB: 0, importe: 400 }] };

async function main() {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({ serviceWorkers: 'block' });
    const guardados = [];
    let token;
    await page.route('**/*', async route => {
      const request = route.request();
      const url = new URL(request.url());
      if (url.origin === ui && !url.pathname.startsWith('/api/')) return route.continue();
      if (url.origin !== api) return route.abort();
      const headers = {
        'access-control-allow-origin': ui, 'access-control-allow-credentials': 'true',
        'access-control-allow-methods': 'GET,POST,PUT,DELETE,OPTIONS',
        'access-control-allow-headers': request.headers()['access-control-request-headers'] || 'content-type',
      };
      const respond = (json, status = 200) => route.fulfill({ json, status, headers });
      if (request.method() === 'OPTIONS') return route.fulfill({ status: 204, headers });
      if (url.pathname === '/api/auth/me') return respond({ idUsuario: 1, usuario: 'audit', rol: 'Administrador' });
      if (url.pathname === base + '/filtros') {
        return respond({ establecimientos: [{ idEstablecimiento: 1, establecimiento: 'Campo de prueba' }],
          tiposDocumento: [{ idTipoDocumento: 1, tipoDocumento: 'Liquidación' }],
          tiposHacienda: [{ idTipoHacienda: 6, tipoHacienda: 'Vacas' }] });
      }
      if (url.pathname === base + '/17/relacionados') return respond([]);
      if (url.pathname === base + '/17/lock') {
        if (request.method() === 'DELETE') return route.fulfill({ status: 204, headers });
        token = request.postDataJSON().lockToken;
        return respond({ idVenta: 17, lockToken: token, expiresAt: '2099-01-01T00:00:00' });
      }
      if (url.pathname === base + '/17' && request.method() === 'GET') return respond(venta);
      if (url.pathname === base + '/17' && request.method() === 'PUT') {
        const body = request.postDataJSON();
        guardados.push({ body, token: request.headers()['x-lock-token'] });
        if (!body.motivoCarencia) return respond({ detail: { error: 'carencia', requiereMotivoCarencia: true,
          mensaje: 'Hay una categoría en período de retiro.',
          avisos: [{ tipo: desconocida ? 'carencia_desconocida' : 'carencia', categoria: 'Vacas',
            datoIncompleto: desconocida, texto: textoAviso }] } }, 409);
        return respond(venta);
      }
      if (url.pathname === base) return respond({ items: [], total: 0, page: 1, pageSize: 25 });
      return route.abort();
    });

    await page.goto(ui + '/ventas/hacienda/17/editar');
    const guardar = page.getByRole('button', { name: 'Guardar', exact: true });
    await guardar.waitFor({ timeout: 45000 });
    await Promise.all([page.waitForResponse(response => response.url() === api + base + '/17' &&
      response.request().method() === 'PUT'), guardar.click()]);
    assert.equal(guardados[0]?.body.motivoCarencia ?? '', '', 'El motivo histórico no se reenvía automáticamente.');
    await page.getByText(textoAviso, { exact: true }).waitFor();
    if (desconocida) await page.getByText(/sin plazo de retiro registrado \(dato incompleto\)/).waitFor();
    const motivo = page.getByRole('textbox', { name: /motivo/i });
    await motivo.fill('Motivo que se descarta al cambiar la fecha');
    await page.locator('input[type=date]').first().fill('2026-11-03');
    await guardar.click();
    await page.getByText(textoAviso, { exact: true }).waitFor();
    assert.equal(guardados[1]?.body.motivoCarencia ?? '', '', 'El motivo anterior no se aplica a la fecha editada.');
    assert.equal(await motivo.inputValue(), '');
    await motivo.fill('Control sintético');
    const continuar = page.getByRole('button', { name: desconocida ? 'Confirmar venta con aviso' : 'Confirmar venta en retiro' });
    await continuar.click();
    await page.waitForURL('**/ventas/hacienda');
    assert.equal(guardados.length, 3);
    assert.equal(guardados[2].body.motivoCarencia, 'Control sintético');
    assert.equal(guardados[0].token, token);
    assert.equal(guardados[1].token, token);
    assert.equal(guardados[2].token, token);
    const { motivoCarencia: _, ...resto } = guardados[2].body;
    const { motivoCarencia: __, ...original } = guardados[1].body;
    assert.deepEqual(resto, original);
    console.log('Edición: aviso visible, motivo explícito, mismos datos y bloqueo conservado.');
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
