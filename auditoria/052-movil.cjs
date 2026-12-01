const { chromium } = require('../frontend/node_modules/playwright');
const assert = require('node:assert/strict');

const ui = `http://127.0.0.1:${Number(process.env.AUDIT_052_UI_PORT || 13182)}`;
const api = 'http://127.0.0.1:18171';
const ruta = '/api/ganaderia';
const aplicaciones = [];
const recuentos = [];
const previasInsumos = [];
const confirmacionesInsumos = [];
const variosDuenos = process.env.AUDIT_052_DUENOS === '1';
const probarInsumos = process.env.AUDIT_052_INSUMOS === '1';
const previaTardia = process.env.AUDIT_052_PREVIA_TARDIA === '1';

async function sinDesborde(page) {
  const [contenido, ventana] = await page.evaluate(() => [
    document.documentElement.scrollWidth, document.documentElement.clientWidth,
  ]);
  assert.ok(contenido <= ventana, `Desborde horizontal: ${contenido} > ${ventana}px`);
}

async function main() {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({ serviceWorkers: 'block', viewport: { width: 360, height: 800 } });
    page.setDefaultTimeout(15000);
    let reanudarPrevia;
    let avisarPrevia;
    const previaEnCurso = new Promise(resolve => { avisarPrevia = resolve; });
    await page.route('**/*', async route => {
      const req = route.request();
      const url = new URL(req.url());
      if (url.origin === ui && !url.pathname.startsWith('/api/')) return route.continue();
      if (url.origin !== api) return route.abort();
      const headers = {
        'access-control-allow-origin': ui, 'access-control-allow-credentials': 'true',
        'access-control-allow-methods': 'GET,POST,OPTIONS',
        'access-control-allow-headers': req.headers()['access-control-request-headers'] || 'content-type',
      };
      if (req.method() === 'OPTIONS') return route.fulfill({ status: 204, headers });
      const enviar = (json, status = 200) => route.fulfill({ json, status, headers });
      if (url.pathname === '/api/auth/me') return enviar({ idUsuario: 1, usuario: 'audit', rol: 'Campo' });
      if (url.pathname === ruta + '/establecimientos') return enviar({ items: [{ id: 2, nombre: 'Campo Sur' }] });
      if (url.pathname === ruta + '/categorias') return enviar({ items: [{ id: 10, nombre: 'Vacas' }] });
      if (url.pathname === ruta + '/sanidad/frascos') return enviar({ items: [{
        idFrasco: 9, idProducto: 1, producto: 'Vacuna sintética', serie: 'AUD',
        vencimiento: '2025-01-01', dosisDisponibles: 2, anulado: false,
      }] });
      if (url.pathname === ruta + '/sanidad/productos') return enviar({ items: [{
        idProducto: 1, dosisPorCabeza: 1, unidadDosis: 'ml',
      }] });
      if (url.pathname === ruta + '/sanidad/aplicaciones' && req.method() === 'POST') {
        const dato = req.postDataJSON();
        aplicaciones.push(dato);
        if (!dato.confirmar) return enviar({ detail: { mensaje: 'Faltan dosis.', faltantes: ['Frasco: faltan 10 dosis'] } }, 409);
        return enviar({ idAplicacion: 1, dosis: 12, bajaStock: 1 }, 201);
      }
      if (url.pathname === ruta + '/stock') return enviar({ categorias: [
        { idCategoria: 10, cabezas: 12, dueno: 'Propia' },
        ...(variosDuenos ? [
          { idCategoria: 10, cabezas: 5, dueno: 'De terceros', duenoNombre: 'Cliente Norte', idDueno: 81 },
          { idCategoria: 10, cabezas: 3, dueno: 'De terceros', duenoNombre: 'Cliente Sur', idDueno: 82 },
        ] : []),
      ] });
      if (url.pathname === ruta + '/recuentos' && req.method() === 'POST') {
        recuentos.push(req.postDataJSON());
        return enviar({ id: 1, diferencias: [] }, 201);
      }
      if (url.pathname === '/api/stock/existencias') return enviar({ items: [{
        idProducto: 21, producto: 'Insumo sintético', tipo: 'Herbicida', unidadBase: 'L', existencia: 20,
      }] });
      if (url.pathname === '/api/stock/existencias/recuento/carga/previsualizar') {
        const carga = req.postDataJSON();
        previasInsumos.push(carga);
        if (previaTardia && previasInsumos.length === 1) {
          await new Promise(resolve => { reanudarPrevia = resolve; avisarPrevia(); });
        }
        const contada = carga.renglones[0].cantidad;
        return enviar({
          fecha: carga.fecha, resumen: { faltante: 1, sobrante: 0, sinDiferencia: 0 },
          conSinImputar: 0, aRevisar: 0,
          renglones: [{ fila: 1, idProducto: 21, producto: 'Insumo sintético', unidadBase: 'L',
            estado: 'faltante', sistema: 20, contada, diferencia: contada - 20, sinImputar: 0,
            ordenes: [{ idOrdenInsumo: 2, idOrdenTrabajo: 32, fecha: carga.fecha, ajuste: 20 - contada }] }],
        });
      }
      if (url.pathname === '/api/stock/existencias/recuento/carga/aplicar') {
        confirmacionesInsumos.push(req.postDataJSON());
        return enviar({ idRecuento: 7, ajustesOrden: 1, sinImputar: 0, faltante: 1, sobrante: 0, sinDiferencia: 0 }, 201);
      }
      return route.abort();
    });

    if (!variosDuenos) {
      await page.goto(ui + '/ganaderia/sanidad/aplicar');
      await page.getByRole('radio', { name: /Vacuna sintética.*Vencido/ }).click();
      await page.getByRole('combobox', { name: /^Categoría/ }).selectOption({ label: 'Vacas' });
      const cabezas = page.getByLabel('Cabezas', { exact: true });
      await cabezas.fill('12');
      await cabezas.press('Tab');
      const registrar = page.getByRole('button', { name: 'Registrar aplicación' });
      assert.equal(await registrar.isDisabled(), true);
      await page.getByLabel(/Motivo de uso de frasco vencido/).fill('Motivo sintético');
      await registrar.click();
      await page.getByText('Frasco: faltan 10 dosis').waitFor();
      await sinDesborde(page);
      await page.getByRole('button', { name: 'Confirmar y registrar igual' }).click();
      await page.getByText('Aplicación registrada', { exact: true }).waitFor();
      assert.deepEqual(aplicaciones.map(a => a.confirmar), [false, true]);
      assert.equal(aplicaciones[1].motivoVencido, 'Motivo sintético');
      assert.equal(aplicaciones[1].detalle[0].cabezas, 12);
      console.log('Aplicación móvil: frasco vencido con motivo y confirmación de faltante a 360 px.');
    }

    await page.goto(ui + '/ganaderia/stock/recuento');
    const guardar = page.getByRole('button', { name: 'Guardar recuento' });
    await guardar.waitFor();
    await page.getByRole('link', { name: 'Recuento insumos', exact: true }).waitFor();
    assert.equal(await page.getByRole('link', { name: 'Compras', exact: true }).count(), 0);
    await sinDesborde(page);
    await guardar.click();
    await page.getByRole('heading', { name: 'Recuento guardado', exact: true }).waitFor();
    assert.equal(recuentos[0].establecimiento, 2);
    assert.deepEqual(recuentos[0].detalle, [
      { categoria: 10, dueno: null, cabezas: 12 },
      ...(variosDuenos ? [
        { categoria: 10, dueno: 81, cabezas: 5 },
        { categoria: 10, dueno: 82, cabezas: 3 },
      ] : []),
    ]);
    console.log('Recuento móvil de hacienda: guardado a 360 px.');

    if (probarInsumos || previaTardia) {
      await page.goto(ui + '/produccion/stock/recuento');
      const cantidad = page.getByPlaceholder('Cantidad contada');
      await cantidad.fill('12,5');
      await cantidad.press('Tab');
      const verDiferencias = page.getByRole('button', { name: /Ver diferencias/ });
      await verDiferencias.click();
      if (previaTardia) {
        await previaEnCurso;
        const antes = await cantidad.inputValue();
        if (await cantidad.isEditable()) {
          await cantidad.fill('10');
          await cantidad.press('Tab');
        }
        const editada = await cantidad.inputValue() !== antes;
        const fin = page.waitForResponse(r => r.url().endsWith('carga/previsualizar'));
        reanudarPrevia();
        await fin;
        if (editada) {
          const siguiente = await Promise.race([
            page.getByRole('heading', { name: 'Vista previa del recuento' }).waitFor().then(() => 'previa'),
            page.getByRole('button', { name: /Ver diferencias/, disabled: false }).waitFor().then(() => 'carga'),
          ]);
          if (siguiente === 'carga') await verDiferencias.click();
        }
      }
      await page.getByRole('heading', { name: 'Vista previa del recuento' }).waitFor();
      await page.getByText(/Orden 32/).waitFor();
      assert.equal(confirmacionesInsumos.length, 0);
      await sinDesborde(page);
      const confirmar = page.getByRole('button', { name: 'Confirmar recuento' });
      assert.equal(await confirmar.isDisabled(), true);
      await page.getByRole('textbox', { name: /Motivo del recuento/ }).fill('Recuento sintético');
      await confirmar.click();
      await page.getByRole('heading', { name: 'Recuento confirmado' }).waitFor();
      assert.deepEqual(confirmacionesInsumos[0].renglones, previasInsumos.at(-1).renglones);
      console.log('Recuento móvil de insumos: vista previa, ajuste y confirmación con motivo a 360 px.');
    }
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
