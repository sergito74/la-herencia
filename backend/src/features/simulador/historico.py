"""Precarga de parámetros desde la historia (FR-009, R4). Solo lectura.

Cada valor sale con su origen ('historico' o 'a_completar') y la cantidad de casos que lo sostienen. Base 2020-2026 en
US$; la campaña 2022/2023 (año 2023, extraordinario) queda fuera de la mediana por defecto (decisión de Sergio).
"""

from __future__ import annotations

import statistics
from collections import defaultdict
from datetime import date, timedelta

from src.db.connection import fetch_all, fetch_one
from src.features.flujo_caja import cotizacion

CAMPANIAS_BASE = ['2020/2021', '2021/2022', '2023/2024', '2024/2025', '2025/2026']  # sin 2022/2023
CENTROS_ESTRUCTURA = ['Adm. General', 'Personal', 'Impuestos', 'Impuestos bancarios']
CENTROS_FUERA = {'Socios'}  # socios y Condominio quedan afuera (decisión de Sergio)
# Ingresos que no salen de la producción: se proyectan como "otros ingresos". Las ventas (granos y hacienda) las
# calcula el motor; socios quedan afuera; los rendimientos del FIMA y lo sin rubro no se proyectan.
INGRESOS_EXCLUIDOS = ('Cuenta de socios', 'Resultados financieros', 'Sin rubro asignado')
# Compras grandes que no se repiten (Q39): fuera del promedio; cada escenario las carga una por una (T035).
RUBROS_INVERSION = ('Bienes de uso', 'Hacienda')
# En los centros de estructura no se proyecta lo que no es estructura: el financiamiento (va aparte), los insumos de
# producción mal imputados a Adm. General y el mantenimiento de instalaciones (tiene su propio presupuesto).
RUBROS_FUERA_ESTRUCTURA = {'Financiamiento', 'Fertilizantes', 'Fumigacion', 'Fungicidas', 'Herbicidas', 'Semillas',
                           'Coadyuvantes', 'Insecticidas', 'Inoculantes', 'Flete insumos', 'Productos Veterinarios',
                           'Analisis laboratorio', 'Seguros Agricolas', 'Gastos Comercializacion',
                           'Insumos productivos', 'Siembra', 'Fertilizacion', 'Confeccion Silo',
                           'Mantenimiento Instalaciones', 'Mantenimiento Construcciones'}


def _p(valor, unidad, origen='historico', casos=None, nota=None):
    return {'valor': None if valor is None else round(float(valor), 6), 'unidad': unidad, 'origen': origen,
            'casos': casos, 'nota': nota}


def _mediana(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def cultivos() -> list[dict]:
    return fetch_all('SELECT c.IdCultivo id, c.Cultivo nombre, m.IdGrano grano, m.EsGanaderia ganaderia '
                     'FROM dbo.Cultivos c JOIN dbo.Map_CultivoResultado m ON m.IdCultivo=c.IdCultivo WHERE m.Activo=1')


def plan_agricola(campania: str) -> list[dict]:
    """Lotes con su cultivo en una campaña (hasta 2 cultivos por lote). La campaña se normaliza: la fina y las pasturas
    cargadas como "2026" son de la campaña 2026/2027. Hectáreas de Lotes.Superficie."""
    return fetch_all("SELECT DISTINCT p.IdLote lote, l.[Numero Lote] numero, p.IdCultivo cultivo, l.Superficie ha "
                     "FROM dbo.PlanAgricola p JOIN dbo.Lotes l ON l.IdLote=p.IdLote "
                     "JOIN dbo.[Campañas] c ON c.[IdCampaña]=p.[IdCampaña] WHERE c.[Campaña] IN (?, ?) AND p.NoSembrado=0",
                     (campania, campania[:4]))


def agricultura(hasta: date | None = None) -> dict[int, dict]:
    """Por cultivo: rinde (qq/ha), precio (US$/t) y mes de cosecha, desde ventas ÷ hectáreas del plan."""
    ha = defaultdict(float)
    for r in fetch_all("SELECT c.[Campaña] camp, p.IdCultivo cul, SUM(l.Superficie) ha FROM dbo.PlanAgricola p "
                       "JOIN dbo.Lotes l ON l.IdLote=p.IdLote JOIN dbo.[Campañas] c ON c.[IdCampaña]=p.[IdCampaña] "
                       "WHERE p.NoSembrado=0 GROUP BY c.[Campaña], p.IdCultivo"):
        ha[(r['camp'], r['cul'])] = float(r['ha'] or 0)
    ventas = fetch_all("SELECT m.IdCultivo cul, v.[Campaña] camp, v.Fecha f, v.[Cantidad vendida] kg, v.[Precio unitario] p, "
                       "v.[Tipo Cambio] tc FROM dbo.[Venta Granos] v JOIN dbo.Map_CultivoResultado m ON m.IdGrano=v.IdProducto "
                       "WHERE m.Activo=1 AND v.Fecha>='2020-07-01' AND v.Fecha<? AND ISNULL(v.[Cantidad vendida],0)>0", (hasta or date(2100, 1, 1),))
    kg, precios, meses = defaultdict(float), defaultdict(list), defaultdict(list)
    for v in ventas:
        kg[(v['camp'], v['cul'])] += float(v['kg'])
        if v['p'] and v['tc']:
            precios[v['cul']].append(float(v['p']) / float(v['tc']))
        f = v['f'] if isinstance(v['f'], date) else date.fromisoformat(str(v['f'])[:10])
        # Meses desde el 1/07 de la campaña del grano: dic y ene quedan juntos y el maíz guardado no se va a julio.
        inicio = int(str(v['camp'])[:4]) if str(v['camp'] or '')[:4].isdigit() else (f.year if f.month >= 7 else f.year - 1)
        meses[v['cul']].append((f.year - inicio) * 12 + f.month - 7)
    out = {}
    todos = cultivos()
    maiz = next((c['id'] for c in todos if c['nombre'].lower().replace('í', 'i').strip() == 'maiz'), None)
    for c in todos:
        rindes = [kg[(camp, c['id'])] / ha[(camp, c['id'])] / 100 for camp in CAMPANIAS_BASE
                  if ha.get((camp, c['id'])) and kg.get((camp, c['id']))]
        if c['ganaderia'] or c['grano'] is None:
            out[c['id']] = {'nombre': c['nombre'], 'ganaderia': True}
            continue
        mes = _mediana(meses[c['id']])
        mes = (round(mes) + 6) % 12 + 1 if mes is not None else None
        out[c['id']] = {
            'nombre': c['nombre'], 'ganaderia': False,
            'rinde': _p(_mediana(rindes), 'qq/ha', 'historico' if rindes else 'a_completar', len(rindes),
                        'Sale de lo vendido: no incluye grano guardado ni consumido'),
            'precio': _p(_mediana(precios[c['id']]), 'US$/t', 'historico' if precios[c['id']] else 'a_completar', len(precios[c['id']])),
            'mesCosecha': _p(mes, 'mes', 'historico' if mes else 'a_completar', len(meses[c['id']])),
        }
    # Granos sin ventas propias (sorgo, maíz diferido): rinde y precio del maíz y el mes de cosecha de siempre, para completar.
    ref = out.get(maiz) or {}
    for cid, a in out.items():
        if a.get('ganaderia') or a['precio'].get('valor') or not ref.get('rinde'):
            continue
        n = a['nombre'].lower()
        mes_def = 5 if 'sorgo' in n else 7 if 'diferido' in n or 'tard' in n else ref['mesCosecha'].get('valor')
        nota = 'Sin ventas propias: se toma el del maíz'
        a['rinde'] = {**ref['rinde'], 'origen': 'a_completar', 'casos': 0, 'nota': nota}
        a['precio'] = {**ref['precio'], 'origen': 'a_completar', 'casos': 0, 'nota': nota}
        a['mesCosecha'] = _p(mes_def, 'mes', 'a_completar', 0, 'Sin ventas propias: mes de cosecha habitual del cultivo')
    return out


def _tc_medio(serie, f):
    c = cotizacion.cotizacion_del_dia(serie, f)
    return c[0] if c else None


def ultimos_12_meses(hoy: date) -> dict:
    """Movimientos reales de los últimos 12 meses, por centro de costo y rubro, en pesos y US$ (FR-023)."""
    from src.features.flujo_caja import repository as flujo

    desde = date(hoy.year - 1, hoy.month, 1)
    hasta = date(hoy.year, hoy.month, 1) - timedelta(days=1)
    datos = flujo.flujo_por_rubro(desde, hasta, 'mes', 'ARS')
    serie = cotizacion.cargar_serie(desde, hasta)
    centros_ars, centros_usd, patron_agri = defaultdict(float), defaultdict(float), defaultdict(float)
    seguro_agri = 0.0
    ingresos_ars, rubros_ingreso = defaultdict(float), defaultdict(float)
    inversiones = []
    for p in datos['_partes']:
        imp = float(p.get('importeArs') or 0)
        f = date.fromisoformat(str(p['fecha'])[:10])
        tc = _tc_medio(serie, f) or 1
        if p['seccion'] == 'egresos' and p.get('rubro') in RUBROS_INVERSION:
            inversiones.append({'fecha': f, 'rubro': p['rubro'], 'centro': p.get('centroCosto'), 'contacto': p.get('contacto'),
                                'ars': -imp, 'usd': round(-imp / tc, 2)})
        elif (p['seccion'] == 'egresos' and p.get('centroCosto') in CENTROS_ESTRUCTURA
              and p.get('rubro') in RUBROS_FUERA_ESTRUCTURA):
            continue
        elif p['seccion'] == 'egresos' and p.get('centroCosto') not in CENTROS_FUERA:
            centros_ars[p['centroCosto']] += -imp
            centros_usd[p['centroCosto']] += -imp / tc
            if p['centroCosto'] == 'Agricultura':
                patron_agri[f.month] += -imp / tc
                if p.get('rubro') == 'Seguros Agricolas':
                    seguro_agri += -imp / tc
        elif p['seccion'] == 'ingresos':
            rubro = (p.get('rubro') or 'Otros ingresos')
            if not rubro.startswith('Venta') and rubro not in INGRESOS_EXCLUIDOS:
                ingresos_ars[rubro] += imp
            rubros_ingreso[rubro] += imp
    total_agri = sum(patron_agri.values()) or 1
    return {'desde': desde, 'hasta': hasta, 'centrosArs': dict(centros_ars), 'centrosUsd': dict(centros_usd),
            'patronAgri': {m: v / total_agri for m, v in patron_agri.items()}, 'otrosIngresosArs': dict(ingresos_ars),
            'rubrosIngreso': dict(rubros_ingreso), 'inversiones': inversiones, 'seguroAgriUsd': seguro_agri}


def tc_hoy(hoy: date) -> tuple[float, date] | None:
    serie = cotizacion.cargar_serie(hoy - timedelta(days=10), hoy)
    return cotizacion.cotizacion_del_dia(serie, hoy)


def devaluacion_mensual(hoy: date) -> tuple[float | None, int]:
    serie = cotizacion.cargar_serie(date(hoy.year - 1, hoy.month, 1), hoy)
    if len(serie) < 30:
        return None, len(serie)
    k = sorted(serie)
    meses = max((k[-1] - k[0]).days / 30.4, 1)
    return (serie[k[-1]] / serie[k[0]]) ** (1 / meses) - 1, len(serie)


def stock_hacienda() -> dict:
    """Último recuento no anulado, por categoría (D27). Los movimientos posteriores quedan para la etapa del rodeo mes a mes."""
    r = fetch_all('SELECT TOP 1 IdRecuento id, Fecha f FROM dbo.GanRecuento WHERE Anulado=0 ORDER BY Fecha DESC, IdRecuento DESC')
    if not r:
        return {'fecha': None, 'categorias': []}
    cats = fetch_all('SELECT c.IdCategoria id, c.Nombre nombre, c.EsReproductor repro, c.Sexo sexo, c.PesoTipicoKg peso, '
                     'SUM(d.Cabezas) cabezas FROM dbo.GanRecuentoDetalle d JOIN dbo.GanCategoria c ON c.IdCategoria=d.IdCategoria '
                     'WHERE d.IdRecuento=? AND d.IdContactoDueno IS NULL '  # la hacienda de terceros es pastaje, no rodeo propio
                     'GROUP BY c.IdCategoria, c.Nombre, c.EsReproductor, c.Sexo, c.PesoTipicoKg', (r[0]['id'],))
    return {'fecha': r[0]['f'], 'categorias': cats}


def hacienda_ventas(hasta: date | None = None) -> dict:
    """Precio US$/kg y peso por cabeza de terneros y vacas, y mes habitual de venta (ventas desde jul/2020).
    En Det_Ventas Hacienda, Cantidad son los kg y Peso Total las cabezas."""
    filas = fetch_all("SELECT v.Fecha f, t.[Tipo de Hacienda] tipo, d.Cantidad kg, d.[Peso Total] cab, d.[Precio unitario (A)] p "
                      "FROM dbo.[Venta Hacienda] v JOIN dbo.[Det_Ventas Hacienda] d ON d.IdVenta=v.IdVenta "
                      "JOIN dbo.[Tipo Hacienda] t ON t.IdTipoHacienda=d.IdTipoProducto "
                      "WHERE v.Fecha>='2020-07-01' AND v.Fecha<? AND d.Cantidad>0 AND d.[Peso Total]>0 AND d.[Precio unitario (A)]>0",
                      (hasta or date(2100, 1, 1),))
    if not filas:
        return {}
    serie = cotizacion.cargar_serie(date(2020, 6, 1), min(hasta or date.today(), date.today()))
    grupos = {'terneros': ('Terneros', 'Novillitos'), 'terneras': ('Terneras',), 'vacas': ('Vacas', 'Vacas conserva')}
    out = {}
    for g, tipos in grupos.items():
        precios, pesos, meses = [], [], defaultdict(float)
        for f in filas:
            if f['tipo'] not in tipos:
                continue
            d = f['f'] if isinstance(f['f'], date) else date.fromisoformat(str(f['f'])[:10])
            tc = _tc_medio(serie, d)
            if tc:
                precios.append(float(f['p']) / tc)
            pesos.append(float(f['kg']) / float(f['cab']))
            meses[d.month] += float(f['cab'])
        mes = max(meses, key=meses.get) if meses else None  # el mes en que más cabezas se venden (las ventas no son parejas)
        out[g] = {'precio': _p(_mediana(precios), 'US$/kg', 'historico' if precios else 'a_completar', len(precios)),
                  'peso': _p(_mediana(pesos), 'kg', 'historico' if pesos else 'a_completar', len(pesos)),
                  'mes': _p(mes, 'mes', 'historico' if mes else 'a_completar', len(meses),
                            'Mes en que más cabezas se vendieron desde jul/2020' if mes else None)}
    return out


def rodeo_inicial() -> dict:
    """Stock del último recuento más los movimientos posteriores, con las categorías y su categoría siguiente; además el
    mes habitual de parición y de cambio de categoría y la mortandad anual, sacados de los movimientos desde jul/2022."""
    st = stock_hacienda()
    cats = fetch_all('SELECT IdCategoria id, Nombre nombre, Sexo sexo, EsReproductor repro, PesoTipicoKg peso, CoefEV ev, '
                     'IdCategoriaSiguiente sig, Orden orden FROM dbo.GanCategoria WHERE Activo=1 ORDER BY Orden')
    stock = {c['id']: float(c['cabezas'] or 0) for c in st['categorias']}
    if st['fecha']:
        movs = fetch_all("SELECT Tipo tipo, IdCategoria cat, IdCategoriaDestino dest, Cabezas cab FROM dbo.GanMovimiento "
                         "WHERE Anulado=0 AND IdContactoDueno IS NULL AND Fecha>? AND Tipo IN ('Venta','Muerte','Nacimiento','Compra','CambioCategoria')",
                         (str(st['fecha'])[:10],))
        for m in movs:
            n = float(m['cab'] or 0)
            if m['tipo'] in ('Venta', 'Muerte'):
                stock[m['cat']] = max(stock.get(m['cat'], 0) - n, 0)
            elif m['tipo'] in ('Nacimiento', 'Compra'):
                stock[m['cat']] = stock.get(m['cat'], 0) + n
            elif m['dest']:
                stock[m['cat']] = max(stock.get(m['cat'], 0) - n, 0)
                stock[m['dest']] = stock.get(m['dest'], 0) + n
    por_mes = fetch_all("SELECT Tipo tipo, MONTH(Fecha) mes, SUM(Cabezas) cab, MIN(Fecha) desde FROM dbo.GanMovimiento "
                        "WHERE Anulado=0 AND IdContactoDueno IS NULL AND Fecha>='2022-07-01' AND Tipo IN ('Nacimiento','CambioCategoria','Muerte') "
                        "GROUP BY Tipo, MONTH(Fecha)")

    def mes_mayor(tipo):
        filas = [f for f in por_mes if f['tipo'] == tipo]
        return max(filas, key=lambda f: f['cab'])['mes'] if filas else None

    muertes = sum(float(f['cab'] or 0) for f in por_mes if f['tipo'] == 'Muerte')
    recuentos = fetch_all("SELECT r.Fecha f, SUM(d.Cabezas) cab FROM dbo.GanRecuento r JOIN dbo.GanRecuentoDetalle d "
                          "ON d.IdRecuento=r.IdRecuento WHERE r.Anulado=0 AND d.IdContactoDueno IS NULL AND r.Fecha>='2022-07-01' GROUP BY r.Fecha")
    grandes = [float(r['cab']) for r in recuentos if float(r['cab'] or 0) >= 100]  # los chicos son recuentos parciales
    anios = max((date.today() - date(2022, 7, 1)).days / 365.25, 1)  # muertes registradas hasta hoy
    mortandad = (muertes / anios) / (sum(grandes) / len(grandes)) if grandes and muertes else None
    return {'fecha': st['fecha'], 'stock': stock, 'categorias': cats, 'mesParicion': mes_mayor('Nacimiento'),
            'mesCambio': mes_mayor('CambioCategoria'), 'mortandad': mortandad, 'casosMortandad': int(muertes)}


TIPOS_CALCULADOS = (1, 3, 7, 22)  # IVA, Ganancias, Ingresos Brutos y anticipos: los calcula el motor (FR-031)


def resultado_real_usd(partes: list[dict]) -> float:
    """Resultado en us$ de los movimientos reales (para Ganancias): sin socios, IVA, créditos ni el propio impuesto."""
    serie = cotizacion.cargar_serie(*(lambda fs: (min(fs), max(fs)))([date.fromisoformat(str(p['fecha'])[:10]) for p in partes])) if partes else {}
    total = 0.0
    for p in partes:
        rubro = p.get('rubro') or ''
        if (p['seccion'] not in ('ingresos', 'egresos') or p.get('centroCosto') in CENTROS_FUERA or rubro in INGRESOS_EXCLUIDOS
                or rubro.startswith('IVA') or 'Ganancias' in rubro or rubro in ('Crédito tomado', 'Devolución de crédito')):
            continue
        f = date.fromisoformat(str(p['fecha'])[:10])
        total += float(p.get('importeArs') or 0) / (_tc_medio(serie, f) or 1)
    return total


def impuestos_12m(hoy: date) -> dict:
    """Lo que hace falta para calcular IVA, Ganancias e Ingresos Brutos desde las ventas y compras proyectadas."""
    desde, hasta = date(hoy.year - 1, hoy.month, 1), date(hoy.year, hoy.month, 1) - timedelta(days=1)
    iva_venta = fetch_all("SELECT AlicuotaIVA a, COUNT(*) n FROM dbo.[Venta Granos] WHERE Fecha>=? AND AlicuotaIVA IS NOT NULL "
                          "GROUP BY AlicuotaIVA ORDER BY COUNT(*) DESC", (date(hoy.year - 2, hoy.month, 1),))
    compras = fetch_all("""
        SELECT cc.[Centro de costos] centro,
               SUM(d.Cantidad*d.[Precio Unitario]*ISNULL(NULLIF(c.[Tipo de Cambio],0),1)) neto,
               SUM(d.Cantidad*d.[Precio Unitario]*ISNULL(NULLIF(c.[Tipo de Cambio],0),1)*ISNULL(d.IVA,0)/100) iva, COUNT(DISTINCT c.IdDeuda) n
        FROM dbo.Det_Compras d JOIN dbo.Compras c ON c.IdDeuda=d.IdCompra
        JOIN dbo.[Centro de costos] cc ON cc.IdCentro=d.IdCentroCostos
        WHERE c.Fecha BETWEEN ? AND ? GROUP BY cc.[Centro de costos]""", (desde, hasta))
    pagos = fetch_all("SELECT IdTipoImpuesto t, Fecha f, CAST(Importe AS float) i FROM dbo.Impuestos WHERE IdTipoImpuesto IN (1,3,7,22) "
                      "AND Fecha>=? ORDER BY Fecha", (date(hoy.year - 3, 1, 1),))
    ventas = fetch_all("SELECT CAST(SUM([Precio unitario]*[Cantidad vendida]/1000) AS float) s FROM dbo.[Venta Granos] "
                       "WHERE Fecha BETWEEN ? AND ?", (desde, hasta))[0]['s'] or 0
    # La alícuota se mide sobre todas las ventas (granos y hacienda), porque el motor la aplica a las dos.
    ventas += fetch_all("SELECT CAST(SUM(d.Cantidad*d.[Precio unitario (A)]) AS float) s FROM dbo.[Venta Hacienda] v "
                        "JOIN dbo.[Det_Ventas Hacienda] d ON d.IdVenta=v.IdVenta WHERE v.Fecha BETWEEN ? AND ?", (desde, hasta))[0]['s'] or 0
    en12 = [p for p in pagos if desde <= p['f'].date() <= hasta]
    gan = [p for p in pagos if p['t'] == 3]
    ganancias = None
    if gan:
        # Impuesto determinado = saldo de la declaración + anticipos del ejercicio (los pagados en los 12 meses anteriores).
        ddjj = gan[-1]['f'].date()
        anticipos = sum(p['i'] for p in pagos if p['t'] == 22 and date(ddjj.year - 1, ddjj.month, ddjj.day) < p['f'].date() < ddjj)
        ganancias = {'importe': gan[-1]['i'] + anticipos, 'saldo': gan[-1]['i'], 'anticipos': anticipos, 'fecha': ddjj}
    iibb = sum(p['i'] for p in en12 if p['t'] == 7)
    return {
        'ivaVenta': float(iva_venta[0]['a']) if iva_venta else None, 'casosIvaVenta': sum(r['n'] for r in iva_venta),
        'ivaCompras': {r['centro']: (float(r['iva']) / (float(r['neto']) + float(r['iva'])) * 100, r['n'])
                       for r in compras if r['neto'] and r['iva']},
        'ganancias': ganancias,
        'iibbPct': iibb / ventas * 100 if ventas else None, 'iibbPagado': iibb,
        'calculadosArs': sum(p['i'] for p in en12),
    }


def _rango(valores: list[float]) -> dict | None:
    """Peor y mejor campaña contra la mediana (1 = igual a la mediana)."""
    xs = [x for x in valores if x]
    med = _mediana(xs)
    if len(xs) < 2 or not med:
        return None
    return {'bajo': min(xs) / med, 'alto': max(xs) / med, 'casos': len(xs)}


def extremos(hasta: date | None = None) -> dict:
    """Peor y mejor campaña de rinde y precio por cultivo, y de precio de la hacienda (T034: pesimista y optimista)."""
    from .tiempo import campania_de
    ha = defaultdict(float)
    for r in fetch_all("SELECT c.[Campaña] camp, p.IdCultivo cul, SUM(l.Superficie) ha FROM dbo.PlanAgricola p "
                       "JOIN dbo.Lotes l ON l.IdLote=p.IdLote JOIN dbo.[Campañas] c ON c.[IdCampaña]=p.[IdCampaña] "
                       "WHERE p.NoSembrado=0 GROUP BY c.[Campaña], p.IdCultivo"):
        ha[(r['camp'], r['cul'])] = float(r['ha'] or 0)
    kg, precios = defaultdict(float), defaultdict(list)
    for v in fetch_all("SELECT m.IdCultivo cul, v.[Campaña] camp, v.[Cantidad vendida] kg, v.[Precio unitario] p, v.[Tipo Cambio] tc "
                       "FROM dbo.[Venta Granos] v JOIN dbo.Map_CultivoResultado m ON m.IdGrano=v.IdProducto "
                       "WHERE m.Activo=1 AND v.Fecha>='2020-07-01' AND v.Fecha<? AND ISNULL(v.[Cantidad vendida],0)>0", (hasta or date(2100, 1, 1),)):
        kg[(v['camp'], v['cul'])] += float(v['kg'])
        if v['p'] and v['tc'] and v['camp'] in CAMPANIAS_BASE:
            precios[(v['cul'], v['camp'])].append(float(v['p']) / float(v['tc']))
    cult = {}
    for c in cultivos():
        if c['ganaderia'] or c['grano'] is None:
            continue
        rindes = [kg[(camp, c['id'])] / ha[(camp, c['id'])] for camp in CAMPANIAS_BASE if ha.get((camp, c['id'])) and kg.get((camp, c['id']))]
        pr = [statistics.mean(precios[(c['id'], camp)]) for camp in CAMPANIAS_BASE if precios.get((c['id'], camp))]
        cult[str(c['id'])] = {'rinde': _rango(rindes), 'precio': _rango(pr)}
    serie = cotizacion.cargar_serie(date(2020, 6, 1), min(hasta or date.today(), date.today()))
    por_camp = defaultdict(list)
    for f in fetch_all("SELECT v.Fecha f, d.[Precio unitario (A)] p FROM dbo.[Venta Hacienda] v "
                       "JOIN dbo.[Det_Ventas Hacienda] d ON d.IdVenta=v.IdVenta "
                      "JOIN dbo.[Tipo Hacienda] t ON t.IdTipoHacienda=d.IdTipoProducto WHERE v.Fecha>='2020-07-01' AND v.Fecha<? AND d.Cantidad>0 "
                      "AND d.[Peso Total]>0 AND d.[Precio unitario (A)]>0 AND t.[Tipo de Hacienda] IN ('Terneros','Terneras','Novillitos','Vacas','Vacas conserva')",
                      (hasta or date(2100, 1, 1),)):
        d = f['f'] if isinstance(f['f'], date) else date.fromisoformat(str(f['f'])[:10])
        tc = _tc_medio(serie, d)
        if tc and campania_de(d) in CAMPANIAS_BASE:
            por_camp[campania_de(d)].append(float(f['p']) / tc)
    return {'cultivos': cult, 'hacienda': _rango([statistics.median(v) for v in por_camp.values()])}


def rodeo_al(fecha: date) -> dict:
    """El rodeo como estaba en esa fecha: el de hoy deshaciendo los movimientos posteriores (prueba contra el pasado)."""
    r = rodeo_inicial()
    stock = dict(r['stock'])
    for m in fetch_all("SELECT Tipo tipo, IdCategoria cat, IdCategoriaDestino dest, Cabezas cab FROM dbo.GanMovimiento "
                       "WHERE Anulado=0 AND IdContactoDueno IS NULL AND Fecha>? AND Tipo IN ('Venta','Muerte','Nacimiento','Compra','CambioCategoria')",
                       (fecha.isoformat(),)):
        n = float(m['cab'] or 0)
        if m['tipo'] in ('Venta', 'Muerte'):
            stock[m['cat']] = stock.get(m['cat'], 0) + n
        elif m['tipo'] in ('Nacimiento', 'Compra'):
            stock[m['cat']] = max(stock.get(m['cat'], 0) - n, 0)
        elif m['dest']:
            stock[m['dest']] = max(stock.get(m['dest'], 0) - n, 0)
            stock[m['cat']] = stock.get(m['cat'], 0) + n
    return {**r, 'fecha': fecha, 'stock': stock}


def pastaje(hoy: date) -> dict | None:
    """Lo cobrado por cabeza por mes en la última liquidación mensual confirmada de pastaje (en pesos)."""
    liq = fetch_one("SELECT TOP 1 IdLiquidacion id, Periodo p, CAST(Neto AS float) neto FROM dbo.PastajeLiquidaciones "
                    "WHERE Estado='confirmada' AND Tipo='mensual' AND Periodo<=? ORDER BY Periodo DESC", (hoy,))
    if not liq:
        return None
    t = fetch_one("SELECT SUM(CAST(Cabezas AS float) * Dias / 30.0) cm, SUM(CAST(Kg AS float)) kg "
                  "FROM dbo.PastajeLiquidacionTramos WHERE IdLiquidacion=?", (liq['id'],))
    if not t or not t['cm']:
        return None
    p = liq['p'] if isinstance(liq['p'], date) else date.fromisoformat(str(liq['p'])[:10])
    return {'periodo': f'{p.month:02d}/{p.year}', 'arsCabMes': liq['neto'] / t['cm'], 'kgCabMes': (t['kg'] or 0) / t['cm']}


# Lo que la liquidación descuenta y no es gasto: percepciones y retenciones (crédito fiscal), IIBB (se calcula aparte)
# y anticipos de calidad que se ajustan en la final.
_NO_GASTO = ('Percepcion IVA', 'Per Iva Rg3337 Gral', 'Ingresos brutos', 'A cuenta de calidad', 'A cobrar en Final (RCC)')
_GRUPO_GRANO = {'maiz diferido': 'maiz', 'soja segunda': 'soja primera'}


def gastos_comercializacion(hasta: date | None = None) -> dict:
    """% de gastos de comercialización sobre las ventas en dólares, por cultivo, como el resultado por cultivo:
    deducciones de las liquidaciones (fletes, comisión, sellado, laboratorio, calidad) más las compras clasificadas
    como comercialización e imputadas al cultivo. Todas las campañas desde 2019/2020 cerradas antes de `hasta`;
    maíz diferido va con maíz y soja de segunda con la de primera. Sin historia, el de todos los granos.
    Hacienda: gastos de las liquidaciones de los consignatarios ÷ ventas brutas (A + B), desde el 1/07/2020."""
    from concurrent.futures import ThreadPoolExecutor
    from src.features.resultado_cultivo import costos
    tope = campania_de_fecha(hasta or date(2100, 1, 1))
    camps = {r['n']: r['id'] for r in fetch_all('SELECT [Campaña] n, [IdCampaña] id FROM dbo.[Campañas]')}
    ventas = [r for r in fetch_all('SELECT IdCultivo c, [Campaña] camp, SUM(VentaDolares) d FROM dbo.vw_ResultadosCultivo_Ventas '
                                   "WHERE [Campaña]>='2019/2020' AND [Campaña]<? GROUP BY IdCultivo, [Campaña]", (tope,))
              if r['d'] and float(r['d']) > 0 and r['camp'] in camps]
    marcas = ','.join('?' * len(_NO_GASTO))
    ded = {(r['c'], r['camp']): float(r['d'] or 0) for r in fetch_all(
        f'SELECT IdCultivo c, [Campaña] camp, SUM(Dolares) d FROM dbo.vw_ResultadosCultivo_Deducciones '
        f'WHERE Detalle NOT IN ({marcas}) GROUP BY IdCultivo, [Campaña]', _NO_GASTO)}

    def compras(r):
        try:
            return sum(float(l.get('montoDolares') or 0) for l in costos.lineas_clasificadas(r['c'], camps[r['camp']])
                       if l.get('clasif') == 4)
        except Exception:  # campaña sin costos armados: solo cuentan las deducciones
            return 0.0
    with ThreadPoolExecutor(max_workers=4) as ex:
        gastos = list(ex.map(compras, ventas))
    nombres = {c['id']: c['nombre'] for c in cultivos()}
    grupo = lambda i: _GRUPO_GRANO.get(str(nombres.get(i, '')).lower().replace('í', 'i').strip(),  # noqa: E731
                                       str(nombres.get(i, '')).lower().replace('í', 'i').strip())
    acum = defaultdict(lambda: [0.0, 0.0, set()])
    for r, g in zip(ventas, gastos):
        a = acum[grupo(r['c'])]
        a[0] += float(r['d'])
        a[1] += ded.get((r['c'], r['camp']), 0) + g
        a[2].add(r['camp'])
    tot_v, tot_g = sum(a[0] for a in acum.values()), sum(a[1] for a in acum.values())
    general = _p(round(tot_g / tot_v * 100, 2) if tot_v else None, '%', 'historico' if tot_v else 'a_completar', len(ventas),
                 'Todos los granos: el cultivo no tiene ventas propias')
    granos = {}
    for i in nombres:
        a = acum.get(grupo(i))
        granos[i] = (_p(round(a[1] / a[0] * 100, 2), '%', 'historico', len(a[2]),
                        f'Fletes, comisión y deducciones de las liquidaciones, más compras de comercialización, ÷ ventas '
                        f'({len(a[2])} campañas)') if a and a[0] else general)
    from src.features.ganaderia import resultado as gan
    renglones, liq = gan.ventas('2020-07-01', (hasta - timedelta(days=1)).isoformat() if hasta else '2100-01-01')
    bruto = sum(gan._f(x['importeA']) + gan._f(x['importeB']) for x in renglones
                if x['esHacienda'] and not (x.get('tipoDoc') or '').startswith('Nota de'))
    bruto += sum(gan._f(x['complemento']) for x in liq)
    hac = _p(round(sum(gan._f(x['gastos']) for x in liq) / bruto * 100, 2) if bruto else None, '%',
             'historico' if bruto else 'a_completar', len(liq),
             'Comisión, fletes, sellos y gastos de las liquidaciones de los consignatarios ÷ ventas brutas, desde 07/2020')
    return {'granos': granos, 'hacienda': hac}


def campania_de_fecha(f: date) -> str:
    a = f.year if f.month >= 7 else f.year - 1
    return f'{a}/{a + 1}'
