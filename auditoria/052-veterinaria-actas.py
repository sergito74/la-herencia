"""Control independiente HTTP y SQL para T071–T075. Solo LocalDB privada y datos sintéticos."""

import json
import os
import runpy
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from io import BytesIO
from threading import Barrier

from fastapi.testclient import TestClient
from openpyxl import Workbook
from pytest import MonkeyPatch
from reportlab.pdfgen import canvas

assert os.environ.get('LA_HERENCIA_LOCALDB_052') == 'LaHerenciaCodex052CierreSanidad'
os.environ['LA_HERENCIA_DSN'] = 'AUDITORIA_052_SANIDAD_INEXISTENTE'
suite = runpy.run_path('tests/localdb/test_ganaderia_e2_localdb.py')

from scripts import ganaderia_tablas_20261125 as e1
from src.auth.tokens import crear_token
from src.features.ganaderia import stock, veterinaria
from src.main import app

sql = suite['_sql']
fecha = date(2026, 11, 2)
base = '/api/ganaderia/sanidad'

with MonkeyPatch.context() as patch:
    migration = suite['localdb'].__wrapped__(patch)
    suite['_aplicar'](migration)
    sql(e1.TABLAS['GanCategoriaAlias'])
    sql('CREATE TABLE dbo.Compras (IdDeuda int PRIMARY KEY, IdContacto int, Fecha date, '
        '[Tipo documento] nvarchar(30), [Nro Documento] nvarchar(50), Moneda nvarchar(15))')
    sql('CREATE VIEW dbo.vw_Compras_ImporteDocumento AS SELECT IdDeuda, 800 AS ImporteDocumento FROM dbo.Compras')
    try:
        sql("INSERT INTO dbo.Compras VALUES (17, 220, ?, N'Factura', 'AUD-17', 'ARS'), "
            "(18, 221, ?, N'Factura', 'AUD-18', 'ARS')", (fecha, fecha))
        vacas = suite['_id']('Vacas')
        patch.setattr(stock, 'stock', lambda f, establecimiento=None, dueno=None: {
            'categorias': [{'idCategoria': vacas, 'categoria': 'Vacas', 'cabezas': 11}]
            if f == fecha and establecimiento == 1 else [],
        })

        def cliente(rol):
            client = TestClient(app, raise_server_exceptions=False)
            client.cookies.set('la_herencia_session', crear_token(id_usuario=0, rol=rol))
            return client

        admin, campo = cliente('Administrador'), cliente('Campo')
        disponibles = campo.get(base + '/facturas-veterinario')
        assert disponibles.status_code == 200, disponibles.text
        assert [r['idCompra'] for r in disponibles.json()['items']] == [17]
        trabajo = {'fecha': fecha.isoformat(), 'tipo': 'Tacto', 'categoria': vacas, 'cabezas': 12,
                   'resultadoPositivo': 10, 'resultadoNegativo': 2, 'idCompra': 17}
        ajena = campo.post(base + '/trabajos', json={**trabajo, 'idCompra': 18})
        assert ajena.status_code == 422, ajena.text

        salida = Barrier(2, timeout=8)

        def guardar():
            salida.wait()
            return cliente('Campo').post(base + '/trabajos', json=trabajo)

        with ThreadPoolExecutor(max_workers=2) as simultaneas:
            primero, segundo = [simultaneas.submit(guardar) for _ in range(2)]
            respuestas = [primero.result(), segundo.result()]
        assert sorted(r.status_code for r in respuestas) in ([201, 409], [201, 422]), [r.text for r in respuestas]
        id_trabajo = next(r.json()['idTrabajo'] for r in respuestas if r.status_code == 201)
        assert campo.get(base + '/facturas-veterinario').json()['items'] == []
        assert sql('SELECT COUNT(*) FROM dbo.GanTrabajoVeterinario')[0][0] == 1

        observado = campo.post(base + '/observados', json={'fecha': fecha.isoformat(), 'caravana': '000123',
                                'cuig': '0009', 'motivo': 'Control sintético', 'idTrabajo': id_trabajo})
        assert observado.status_code == 201, observado.text
        assert tuple(sql('SELECT Caravana, Cuig, Resultado, Destino FROM dbo.GanObservado')[0]) == ('000123', '0009', None, None)
        print('T071: factura del veterinario única bajo concurrencia y caravana/CUIG como texto.')

        legado = os.environ.get('AUDIT_052_ACTA_LEGADO') == '1'
        libro = Workbook()
        libro.active.append(['Categoria' if legado else 'Categoría', 'Cabezas'])
        libro.active.append(['Vacas', 9])
        archivo = BytesIO()
        libro.save(archivo)
        datos = {'fecha': fecha.isoformat(), 'establecimiento': '1'}

        def enviar(sesion, accion, nombre):
            return sesion.post(base + '/actas/' + accion, data=datos, files={'archivo': (nombre, archivo.getvalue())})

        def filas_acta():
            return tuple(sql(f'SELECT COUNT(*) FROM dbo.{tabla}')[0][0] for tabla in (
                'GanImportacion', 'GanActaVacunacion', 'GanActaDetalle',
            ))

        assert enviar(campo, 'previsualizar', 'acta.xlsx').status_code == 403
        previo = enviar(admin, 'previsualizar', 'acta.xlsx')
        assert previo.status_code == 200 and filas_acta() == (0, 0, 0), previo.text
        guardado = enviar(admin, 'confirmar', 'acta.xlsx')
        assert guardado.status_code == 200 and filas_acta() == (1, 1, 1), guardado.text
        reintento = enviar(admin, 'confirmar', 'acta-renombrada.xlsx')
        assert reintento.status_code == 200 and filas_acta() == (1, 1, 1), reintento.text
        ideal = {**guardado.json(), 'reprocesado': True}
        if legado:
            assert reintento.json() == {key: value for key, value in ideal.items() if key != 'idActa'}, reintento.text
            print('Anterior: el reintento no duplicó filas, pero perdió la referencia del acta original.')
        else:
            assert reintento.json() == ideal, (ideal, reintento.text)
        contraste, = veterinaria.actas_vs_teorica()
        diferencia, = contraste['diferencias']
        assert (diferencia['cabezasActa'], diferencia['cabezasTeorica'], diferencia['diferencia']) == (9, 11, -2), contraste
        print('T072: previsualización sin escrituras, idempotencia por contenido y contraste con stock al corte.')
        if not legado:
            pdf = BytesIO()
            documento = canvas.Canvas(pdf)
            documento.drawString(72, 740, 'Acta sintética para control de respaldo')
            documento.save()
            contenido = pdf.getvalue()
            transcripcion = {**datos, 'renglones': json.dumps([{'categoria': 'Vacas', 'cabezas': 11}])}

            def carga_pdf(accion, nombre, formulario):
                return admin.post(base + '/actas/manual/' + accion, data=formulario,
                                  files={'archivo': (nombre, contenido, 'application/pdf')})

            borrador = carga_pdf('previsualizar', 'escaneo.pdf', transcripcion)
            assert borrador.status_code == 200 and filas_acta() == (1, 1, 1), borrador.text
            acta = carga_pdf('confirmar', 'escaneo.pdf', transcripcion)
            assert acta.status_code == 200 and filas_acta() == (2, 2, 2), acta.text
            id_acta = acta.json()['idActa']
            archivo_db = sql('SELECT Contenido FROM dbo.GanActaVacunacion WHERE IdActa=?', (id_acta,))[0][0]
            assert bytes(archivo_db) == contenido
            respaldo = f'{base}/actas/{id_acta}/archivo'
            assert campo.get(respaldo).status_code == 403
            descarga = admin.get(respaldo)
            assert descarga.status_code == 200 and descarga.content == contenido
            repetida = carga_pdf('confirmar', 'acta-escaneada-renombrada.pdf', transcripcion)
            assert repetida.json() == {**acta.json(), 'reprocesado': True} and filas_acta() == (2, 2, 2)
            print('T072: original PDF conservado byte a byte y descarga reservada al administrador.')
    finally:
        sql('DROP VIEW dbo.vw_Compras_ImporteDocumento')
        sql('DROP TABLE dbo.Compras')
        sql('DROP TABLE dbo.GanCategoriaAlias')
