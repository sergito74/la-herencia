const { chromium } = require('../frontend/node_modules/playwright');
const assert = require('node:assert/strict');

const ui = `http://127.0.0.1:${Number(process.env.AUDIT_052_UI_PORT || 13171)}`;
const api = 'http://127.0.0.1:18171';
const ruta = '/api/ganaderia/sanidad';
const fecha = '2026-11-29';

async function sesion(browser, rol) {
  const page = await browser.newPage({ serviceWorkers: 'block' });
  const altas = [];
  const aplicaciones = [];
  const ediciones = [];
  const correcciones = [];
  const confirmaciones = [];
  let liberarPreview;
  let avisarPreviewPendiente;
  const previewPendiente = new Promise(resolve => { avisarPreviewPendiente = resolve; });
  await page.route('**/*', async route => {
    const req = route.request();
    const url = new URL(req.url());
    if (url.origin === ui && !url.pathname.startsWith('/api/')) return route.continue();
    if (url.origin !== api) return route.abort();
    const headers = { 'access-control-allow-origin': ui, 'access-control-allow-credentials': 'true',
      'access-control-allow-methods': 'GET,POST,PUT,OPTIONS',
      'access-control-allow-headers': req.headers()['access-control-request-headers'] || 'content-type' };
    if (req.method() === 'OPTIONS') return route.fulfill({ status: 204, headers });
    const respond = (json, status = 200) => route.fulfill({ json, headers, status });
    if (url.pathname === '/api/auth/me') return respond({ idUsuario: 1, usuario: 'audit', rol });
    if (url.pathname === '/api/ganaderia/categorias') return respond({ items: [{ id: 10, nombre: 'Vacas' }] });
    if (url.pathname === '/api/ganaderia/establecimientos') return respond({ items: [
      { id: 1, nombre: 'Establecimiento Norte' },
      { id: 2, nombre: 'Establecimiento Sur' },
    ] });
    if (url.pathname === ruta + '/avisos') return respond({ avisos: [{ tipo: 'frasco_vencido', texto: 'Frasco sintético próximo a revisión.' }] });
    if (url.pathname === ruta + '/requerimiento') return respond({ ejercicio: 2026, renglones: [] });
    if (/\/sanidad\/(plan\/\d+|productos\/1)$/.test(url.pathname) && req.method() === 'PUT') {
      ediciones.push({ ruta: url.pathname, datos: req.postDataJSON() });
      return respond({ ok: true });
    }
    if (/\/sanidad\/plan\/\d+$/.test(url.pathname)) return respond({ ejercicio: 2026, renglones: [], campanias: [] });
    if (url.pathname === ruta + '/productos') return respond({ tipos: ['vacuna'], items: [
      { idProducto: 1, producto: 'Vacuna sintética', tipo: 'vacuna', dosisPorCabeza: 1, unidadDosis: 'ml', carenciaDias: null },
    ] });
    if (url.pathname === ruta + '/trabajos') {
      if (req.method() === 'POST') { altas.push(req.postDataJSON()); return respond({ idTrabajo: 1 }, 201); }
      return respond({ items: [], tipos: ['Tacto'] });
    }
    if (url.pathname === ruta + '/facturas-veterinario') {
      return respond({ items: [{ idCompra: 17, fecha, tipoDocumento: 'Factura', numeroDocumento: 'AUD-17', importe: 800 }] });
    }
    if (url.pathname === ruta + '/frascos') return respond({ items: [{ idFrasco: 1, idProducto: 1,
      serie: 'AUD', producto: 'Producto sintético', dosisDisponibles: 20, vencimiento: '2027-01-03', anulado: false }] });
    if (url.pathname === ruta + '/aplicaciones' && req.method() === 'POST') {
      aplicaciones.push(req.postDataJSON());
      return respond({ idAplicacion: 1 }, 201);
    }
    if (url.pathname === ruta + '/aplicaciones') {
      const corregida = correcciones.at(-1);
      return respond({ items: [{ idAplicacion: 31, fecha, establecimiento: 2, idFrasco: 1, idProducto: 1,
        producto: 'Aplicación sintética anterior', carenciaDias: corregida?.carenciaDias ?? null,
        fuenteCarencia: corregida?.fuenteCarencia ?? null, sinCarencia: !corregida, anulado: false }] });
    }
    if (url.pathname === ruta + '/aplicaciones/31/carencia' && req.method() === 'PUT') {
      correcciones.push(req.postDataJSON());
      return respond({ idAplicacion: 31, carenciaDias: correcciones.at(-1).carenciaDias });
    }
    if (url.pathname === ruta + '/aplicaciones/31/carencia/historial') {
      return respond({ items: correcciones.map((c, i) => ({ idHistorial: i + 1, idAplicacion: 31,
        carenciaDiasAnterior: null, fuenteCarenciaAnterior: null, carenciaDiasNueva: c.carenciaDias,
        fuenteCarenciaNueva: c.fuenteCarencia, motivo: c.motivo, usuario: 'Auditoría 052',
        fechaCorreccion: '2026-11-30T10:30:00' })) });
    }
    if (url.pathname === ruta + '/actas') return respond({ items: [], contraste: [] });
    if (/\/actas\/(manual\/)?previsualizar$/.test(url.pathname)) {
      const carga = req.postData();
      if (/acta-error\.(xlsx|pdf)/.test(carga)) return respond({ detail: 'Acta sintética rechazada.' }, 422);
      if (carga.includes('acta-lenta.xlsx')) {
        await new Promise(resolve => {
          liberarPreview = resolve;
          avisarPreviewPendiente();
        });
      }
      return respond({ conteos: { nuevos: 1, existentes: 0, incompletos: 0 },
        filas: [{ fila: 1, estado: 'nuevo', categoria: 'Vacas', cabezas: 12, fundamento: 'Acta sintética' }] });
    }
    if (/\/actas\/(manual\/)?confirmar$/.test(url.pathname)) {
      const carga = await new Response(req.postDataBuffer(), {
        headers: { 'content-type': req.headers()['content-type'] },
      }).formData();
      confirmaciones.push({ archivo: carga.get('archivo').name, fecha: carga.get('fecha'),
        establecimiento: carga.get('establecimiento'), renglones: carga.get('renglones') });
      return respond({ conteos: { nuevos: 1, existentes: 0, incompletos: 0 }, filas: [] });
    }
    return route.abort();
  });
  await page.goto(ui + '/ganaderia/sanidad');
  await page.getByText('Frasco sintético próximo a revisión.').waitFor({ timeout: 45000 });
  return { page, altas, aplicaciones, ediciones, correcciones, confirmaciones, previewPendiente, responderPreview: () => liberarPreview() };
}

async function main() {
  const browser = await chromium.launch();
  try {
    const { page, altas, ediciones, correcciones, confirmaciones, previewPendiente, responderPreview } = await sesion(browser, 'Administrador');
    assert.equal(await page.getByRole('tab').count(), 8);
    await page.getByRole('tab', { name: 'Trabajos' }).click();
    await page.getByRole('button', { name: 'Nuevo trabajo' }).click();
    await page.getByRole('radio', { name: /Factura AUD-17/ }).check();
    const cabezas = page.getByLabel('Cabezas', { exact: true });
    await cabezas.fill('12');
    await cabezas.press('Tab');
    await page.getByRole('button', { name: 'Guardar', exact: true }).click();
    await page.getByText('Factura del veterinario (opcional)').waitFor({ state: 'hidden' });
    assert.equal(altas.length, 1);
    assert.equal(altas[0].idCompra, 17);

    await page.getByRole('tab', { name: 'Actas' }).click();
    await page.getByRole('button', { name: 'Cargar acta' }).click();
    const archivo = {
      name: 'acta-sintetica.xlsx',
      mimeType: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
      buffer: Buffer.from('Archivo sintético para verificar el estado del botón.'),
    };
    await page.getByLabel('Archivo').setInputFiles(archivo);
    const confirmar = page.getByRole('button', { name: 'Confirmar', exact: true });
    const confirmaSinVistaPrevia = await confirmar.isEnabled();
    assert.equal(confirmaSinVistaPrevia, process.env.AUDIT_052_PANTALLA_LEGADO === '1');
    console.log(`Actas: Confirmar ${confirmaSinVistaPrevia ? 'habilitado' : 'bloqueado'} antes de previsualizar.`);
    await page.getByRole('button', { name: 'Previsualizar', exact: true }).click();
    await page.getByText(/Acta sintética/).waitFor();
    assert.equal(await confirmar.isEnabled(), true);
    await page.getByLabel('Archivo').setInputFiles({
      ...archivo, name: 'otra-acta.xlsx', buffer: Buffer.from('Otra acta sintética.'),
    });
    assert.equal(await confirmar.isEnabled(), process.env.AUDIT_052_PANTALLA_LEGADO === '1');
    console.log('Actas: verificado el estado de Confirmar después de sustituir el archivo previsualizado.');
    if (process.env.AUDIT_052_PANTALLA_LEGADO !== '1') {
      const previsualizar = page.getByRole('button', { name: 'Previsualizar', exact: true });
      const entrada = page.getByLabel('Archivo');
      const establecimiento = page.getByLabel('Establecimiento');
      await establecimiento.selectOption({ label: 'Establecimiento Sur' });
      assert.equal(await confirmar.isEnabled(), false);
      await entrada.setInputFiles({ ...archivo, name: 'acta-error.xlsx' });
      await previsualizar.click();
      await page.getByText('Acta sintética rechazada.').waitFor();
      assert.equal(await confirmar.isEnabled(), false);

      await entrada.setInputFiles({ ...archivo, name: 'acta-lenta.xlsx' });
      await previsualizar.click();
      await previewPendiente;
      await entrada.setInputFiles(archivo);
      const respuestaTardia = page.waitForResponse(r => r.url() === api + ruta + '/actas/previsualizar');
      responderPreview();
      await respuestaTardia;
      await page.getByRole('button', { name: 'Previsualizar', exact: true, disabled: false }).waitFor();
      assert.equal(await confirmar.isEnabled(), false);
      await previsualizar.click();
      await page.getByText(/Acta sintética/).waitFor();
      const fechaRevisada = await page.getByLabel('Fecha').inputValue();
      await confirmar.click();
      await page.getByRole('button', { name: 'Confirmar', exact: true }).waitFor({ state: 'hidden' });
      assert.equal(confirmaciones.length, 1);
      assert.equal(confirmaciones[0].archivo, archivo.name);
      assert.equal(confirmaciones[0].fecha, fechaRevisada);
      assert.equal(confirmaciones[0].establecimiento, '2');
      console.log('Actas: rechazo, reintento y confirmación de la carga previsualizada con API simulada.');

      await page.getByRole('button', { name: 'Cargar acta' }).click();
      await page.getByRole('button', { name: 'PDF / foto escaneada' }).click();
      await entrada.setInputFiles({ name: 'acta.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF-1.4') });
      const categoria = page.getByPlaceholder('Categoría');
      await categoria.fill('Vacas');
      const cabezasActa = categoria.locator('..').locator('input').nth(1);
      await cabezasActa.fill('12');
      await cabezasActa.press('Tab');
      assert.equal(await confirmar.isEnabled(), false);
      await entrada.setInputFiles({ name: 'acta-error.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF-1.4') });
      await previsualizar.click();
      await page.getByText('Acta sintética rechazada.').waitFor();
      assert.equal(await confirmar.isEnabled(), false);
      await entrada.setInputFiles({ name: 'acta.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF-1.4') });
      await previsualizar.click();
      await page.getByText(/Acta sintética/).waitFor();
      await page.getByLabel('Fecha').fill('2026-11-28');
      assert.equal(await confirmar.isEnabled(), false);
      await previsualizar.click();
      await page.getByText(/Acta sintética/).waitFor();
      await establecimiento.selectOption({ label: 'Establecimiento Sur' });
      assert.equal(await confirmar.isEnabled(), false);
      await previsualizar.click();
      await page.getByText(/Acta sintética/).waitFor();
      await cabezasActa.fill('15');
      await cabezasActa.press('Tab');
      assert.equal(await confirmar.isEnabled(), false);
      await previsualizar.click();
      await page.getByText(/Acta sintética/).waitFor();
      await confirmar.click();
      await confirmar.waitFor({ state: 'hidden' });
      assert.deepEqual(confirmaciones[1], { archivo: 'acta.pdf', fecha: '2026-11-28', establecimiento: '2',
        renglones: JSON.stringify([{ categoria: 'Vacas', cabezas: 15 }]) });

      await page.getByRole('tab', { name: 'Productos' }).click();
      await page.getByRole('button', { name: 'Editar', exact: true }).click();
      await page.getByLabel('Dosis por cabeza').fill('2');
      await page.getByLabel('Dosis por cabeza').press('Tab');
      await page.getByRole('button', { name: 'Guardar', exact: true }).click();
      await page.getByText('Editar producto sanitario').waitFor({ state: 'hidden' });
      assert.equal(ediciones[0].datos.dosisPorCabeza, 2);
      await page.getByRole('tab', { name: /Plan/ }).click();
      await page.getByRole('button', { name: 'Editar plan', exact: true }).click();
      await page.getByRole('button', { name: 'Agregar campaña' }).click();
      await page.getByLabel('Desde').fill('2026-11-01');
      await page.getByLabel('Hasta').fill('2026-11-30');
      await page.getByRole('button', { name: 'Agregar renglón' }).click();
      await page.getByRole('combobox', { name: /^Categoría/ }).selectOption({ label: 'Vacas' });
      await page.getByRole('combobox', { name: /^Producto/ }).selectOption({ label: 'Vacuna sintética' });
      await page.getByLabel('Dosis', { exact: true }).fill('2');
      await page.getByLabel('Dosis', { exact: true }).press('Tab');
      await page.getByRole('button', { name: /Guardar/ }).click();
      await page.getByText(/Editar plan sanitario/).waitFor({ state: 'hidden' });
      assert.equal(ediciones[1].datos.campanias[0].hasta, '2026-11-30');
      assert.deepEqual(ediciones[1].datos.renglones[0], {
        idCategoria: 10, mes: 4, idProducto: 1, dosisPorCabeza: 2, obligatoria: false,
      });
      console.log('Administrador: acta PDF con datos revisados, edición de producto y campaña del plan.');
    }

    if (process.env.AUDIT_052_CARENCIA === '1') {
      await page.getByRole('tab', { name: 'Aplicaciones' }).click();
      await page.getByRole('button', { name: 'Cargar plazo' }).click();
      const plazo = page.getByLabel('Plazo de retiro (días)');
      await plazo.fill('3');
      await plazo.press('Tab');
      await page.getByLabel('Fuente del plazo').fill('Prospecto sintético');
      const guardar = page.getByRole('button', { name: 'Guardar corrección' });
      assert.equal(await guardar.isDisabled(), true);
      await page.getByLabel('Motivo de la corrección').fill('Revisión de auditoría');
      await guardar.click();
      await guardar.waitFor({ state: 'hidden' });
      assert.deepEqual(correcciones, [{ carenciaDias: 3, fuenteCarencia: 'Prospecto sintético', motivo: 'Revisión de auditoría' }]);
      await page.getByRole('button', { name: 'Corregir plazo' }).waitFor();
      await page.getByRole('button', { name: 'Historial', exact: true }).click();
      await page.getByText('Motivo: Revisión de auditoría').waitFor();
      await page.getByText(/30\/11\/2026/).last().waitFor();
      console.log('Plazo de retiro: corrección con fuente y motivo, e historial visible.');
    }

    const { page: campo, aplicaciones } = await sesion(browser, 'Campo');
    await Promise.all([campo.waitForResponse(r => r.url() === api + ruta + '/frascos'),
      campo.getByRole('tab', { name: 'Aplicaciones' }).click()]);
    await campo.getByText(/Registrar una aplicación descuenta/).waitFor();
    const botonCampo = await campo.getByRole('button', { name: 'Registrar aplicación' }).count();
    if (process.env.AUDIT_052_PANTALLA_LEGADO === '1') {
      assert.equal(botonCampo, 0);
      console.log('Pendiente T074: Campo puede entrar a Aplicaciones pero no registrar desde la pantalla.');
    } else {
      assert.equal(botonCampo, 1);
      assert.equal(await campo.getByRole('button', { name: 'Cargar plazo' }).count(), 0);
      await campo.getByRole('button', { name: 'Registrar aplicación' }).click();
      await campo.getByLabel('Establecimiento').selectOption({ label: 'Establecimiento Sur' });
      await campo.getByLabel('Categoría').selectOption({ label: 'Vacas' });
      await campo.getByLabel('Cabezas', { exact: true }).fill('12');
      await campo.getByLabel('Cabezas', { exact: true }).press('Tab');
      await campo.getByRole('button', { name: 'Registrar', exact: true }).click();
      await campo.getByRole('button', { name: 'Registrar', exact: true }).waitFor({ state: 'hidden' });
      assert.equal(aplicaciones.length, 1);
      assert.equal(aplicaciones[0].establecimiento, 2);
      console.log('Campo: aplicación registrada en el establecimiento seleccionado por nombre.');
    }
    console.log('Sanidad: ocho solapas y envío de la factura marcada desde Trabajos.');
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
