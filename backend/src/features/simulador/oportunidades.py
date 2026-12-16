"""Oportunidades (T039): comparaciones explícitas contra el escenario, no un ranking.

Cada alternativa se arma como líneas que se suman (o restan) a la proyección del escenario; el motor recalcula
impuestos y saldo, y la diferencia se mide en resultado (us$ por campaña) y en saldo mínimo.

- Mezcla de cultivos: las ha del cultivo de menor margen por ha pasan al de mayor margen (margen = venta − costo
  del estimador de costos de ese cultivo).
- Vender o guardar en silo: la cosecha del cultivo se vende N meses después, al futuro de ese mes, pagando el silo.
- Recría de machos: los terneros machos se venden como novillitos N meses después, con el costo por cabeza de esos meses.
- Pastaje contra recría propia: el pasto de esos meses se alquila a terceros por cabeza en lugar de recriar.
- Suma asegurada: prima e indemnización del seguro de granizo de cada cultivo, con y sin granizo.
"""

from __future__ import annotations

from datetime import date

from .inversiones import _mas_meses
from .tiempo import fecha_venta_grano

FINA = ('trigo', 'cebada')


def _n(x: float, dec: int = 0) -> str:
    t = f'{x:,.{dec}f}'
    return t.replace(',', '\x00').replace('.', ',').replace('\x00', '.')


def _l(fecha: date, actividad: str, rubro: str, usd: float, formula: str, oportunidad: str) -> dict:
    return {'fecha': fecha, 'actividad': actividad, 'rubro': rubro, 'capa': 'S', 'moneda': 'USD', 'importe': round(usd, 2),
            'origen': {'tipo': 'oportunidad', 'id': oportunidad}, 'formula': formula, 'aCompletar': False}


def _cultivo(ambito: str) -> str:
    return ambito.split('cultivo=')[-1] if 'cultivo=' in ambito else ''


def ventas_de(lineas: list[dict], campania: str, cultivo: str) -> list[dict]:
    """Ventas proyectadas del cultivo en la campaña (una por lote)."""
    return [l for l in lineas if (l.get('origen') or {}).get('clave') == 'agri.rinde' and l['origen'].get('campania') == campania
            and _cultivo(l['origen'].get('ambito', '')) == str(cultivo) and l['usd'] > 0]


def silo(ventas: list[dict], nombre: str, precio_cosecha: float, meses: int, costo_t: float, fut_cosecha: float,
         fut_tarde: float, posicion: str, merma_pct: float = 0) -> list[dict]:
    """No vender a cosecha: se resta la venta, se paga el silo al embolsar y se vende más tarde lo que queda después de
    la merma. El precio de más tarde es el del escenario × lo que el futuro paga por esperar (misma curva de futuros),
    así la diferencia es la prima por guardar y no la diferencia entre el precio cargado y el futuro."""
    if not ventas or not precio_cosecha or not fut_cosecha:
        return []
    t = sum(l['usd'] for l in ventas) / precio_cosecha
    f = min(l['fecha'] for l in ventas)
    tarde = _mas_meses(f, meses)
    prima = fut_tarde / fut_cosecha
    quedan = t * (1 - merma_pct / 100)
    return [
        _l(f, 'agricultura', f'Venta {nombre}', -t * precio_cosecha,
           f'{_n(t)} t de {nombre.lower()} que no se venden a cosecha × us$ {_n(precio_cosecha)}/t', 'silo'),
        _l(f, 'agricultura', 'Silo bolsa', -t * costo_t, f'{_n(t)} t × us$ {_n(costo_t, 1)}/t de silo bolsa', 'silo'),
        _l(tarde, 'agricultura', f'Venta {nombre}', quedan * precio_cosecha * prima,
           f'{_n(quedan)} t ({_n(merma_pct, 1)} % de merma) vendidas {meses} meses después × us$ {_n(precio_cosecha)}/t × '
           f'{_n(prima, 3)} (futuro de {posicion} us$ {_n(fut_tarde)} ÷ futuro de cosecha us$ {_n(fut_cosecha)})', 'silo'),
    ]


def margenes(v, campania: str, costos: dict[str, float]) -> list[dict]:
    """Margen por ha de cada cultivo de la campaña: rinde × precio − costo del cultivo (sin la fina, que va en doble cultivo)."""
    por = {}
    for amb in v.ambitos('agri.rinde'):
        cul = _cultivo(amb)
        ha, rinde = v.get('agri.ha', amb, campania), v.get('agri.rinde', amb, campania)
        if not (ha and rinde):
            continue
        d = por.setdefault(cul, {'ha': 0.0, 'qq': 0.0})
        d['ha'] += ha
        d['qq'] += ha * rinde
    out = []
    for cul, d in por.items():
        fila = v.fila('agri.precio', f'cultivo={cul}', campania) or {}
        nombre, precio = fila.get('ambitoTexto', cul), v.get('agri.precio', f'cultivo={cul}', campania)
        mes = v.get('agri.mes_cosecha', f'cultivo={cul}', campania)
        if not (precio and mes) or cul not in costos or any(x in nombre.lower() for x in FINA + ('segunda',)):
            continue
        rinde = d['qq'] / d['ha']
        ingreso = rinde / 10 * precio
        out.append({'cultivo': cul, 'nombre': nombre, 'ha': round(d['ha'], 1), 'rinde': round(rinde, 1), 'precio': round(precio, 2),
                    'ingresoHa': round(ingreso, 2), 'costoHa': round(costos[cul], 2), 'margenHa': round(ingreso - costos[cul], 2),
                    'fechaVenta': fecha_venta_grano(nombre, campania, int(mes))})
    return sorted(out, key=lambda x: -x['margenHa'])


def mezcla(tabla: list[dict], campania: str, patron: dict[int, float], hoy: date, pct: float = 100) -> list[dict]:
    """El `pct` % de las ha del cultivo de menor margen se siembra con el de mayor margen."""
    if len(tabla) < 2:
        return []
    mejor, peor = tabla[0], tabla[-1]
    ha = peor['ha'] * pct / 100
    out = [
        _l(peor['fechaVenta'], 'agricultura', f"Venta {peor['nombre']}", -ha * peor['ingresoHa'],
           f"{_n(ha, 1)} ha que dejan de ser {peor['nombre'].lower()} × us$ {_n(peor['ingresoHa'])}/ha ({campania})", 'mezcla'),
        _l(mejor['fechaVenta'], 'agricultura', f"Venta {mejor['nombre']}", ha * mejor['ingresoHa'],
           f"{_n(ha, 1)} ha más de {mejor['nombre'].lower()} × us$ {_n(mejor['ingresoHa'])}/ha ({campania})", 'mezcla'),
    ]
    dif = ha * (mejor['costoHa'] - peor['costoHa'])
    ini = int(campania[:4])
    pesos = patron or {m: 1 / 12 for m in range(1, 13)}
    for mes, w in pesos.items():
        f = date(ini if mes >= 7 else ini + 1, int(mes), 15)
        if f >= hoy and dif * w:
            out.append(_l(f, 'agricultura', 'Costos agrícolas', -dif * w,
                          f"{_n(ha, 1)} ha × (us$ {_n(mejor['costoHa'])} − us$ {_n(peor['costoHa'])}/ha) × {_n(w * 100)} % del año", 'mezcla'))
    return out


def recria(ventas_terneros: list[dict], meses: int, kg_dia: float, pct_precio: float, costo_cab: float, hasta: date,
           mortandad_pct: float = 0) -> list[dict]:
    """Los machos se venden como novillitos `meses` después, con lo que engordan por día y descontando la mortandad;
    mientras tanto cuestan lo mismo por cabeza que el rodeo."""
    out = []
    for e in ventas_terneros:
        venta = _mas_meses(e['fecha'], meses)
        if venta > hasta:
            continue
        cab, kt, pt = e['cabezas'], e['kg'], e['usdKg']
        p = pt * pct_precio / 100
        kg = kt + kg_dia * (venta - e['fecha']).days
        vivos = cab * (1 - mortandad_pct / 100 * meses / 12)
        out.append(_l(e['fecha'], 'ganaderia', 'Venta de terneros', -cab * kt * pt,
                      f'{_n(cab)} terneros que no se venden al destete × {_n(kt)} kg × us$ {_n(pt, 2)}/kg', 'recria'))
        out.append(_l(venta, 'ganaderia', 'Venta de novillos', vivos * kg * p,
                      f'{_n(vivos)} novillitos (después de la mortandad) × {_n(kg)} kg ({_n(kt)} kg + {_n(kg_dia, 2)} kg/día) '
                      f'× us$ {_n(p, 2)}/kg ({_n(pct_precio)} % del ternero)', 'recria'))
        for k in range(1, meses + 1):
            out.append(_l(_mas_meses(e['fecha'], k), 'ganaderia', 'Costos ganaderos', -cab * costo_cab / 12,
                          f'{_n(cab)} novillitos en recría × us$ {_n(costo_cab)}/cabeza al año ÷ 12', 'recria'))
    return out


def pastaje(ventas_terneros: list[dict], meses: int, usd_cab_mes: float, hasta: date, ev: float = 1.0) -> list[dict]:
    """Los machos se venden al destete y su pasto se alquila a terceros por los mismos meses. `ev`: cuántas cabezas de
    terceros entran por cada ternero (equivalente vaca del ternero ÷ el de la hacienda que se toma)."""
    out = []
    for e in ventas_terneros:
        if _mas_meses(e['fecha'], meses) > hasta:
            continue
        cab = e['cabezas'] * ev
        for k in range(1, meses + 1):
            out.append(_l(_mas_meses(e['fecha'], k), 'ganaderia', 'Pastaje', cab * usd_cab_mes,
                          f"{_n(cab)} cabezas de terceros (el pasto de {_n(e['cabezas'])} terneros) × us$ {_n(usd_cab_mes, 2)} por cabeza por mes",
                          'pastaje'))
    return out


def granizo(v, campania: str, cultivo: str, dano: float, hoy: date) -> list[dict]:
    """Un granizo del `dano` % en todos los lotes del cultivo, a mediados de enero."""
    f = max(date(int(campania[:4]) + 1, 1, 15), hoy)
    return [{'id': -1 - i, 'tipo': 'granizo', 'campania': campania, 'fecha': f, 'ambito': amb, 'porcentaje': dano, 'detalle': {}}
            for i, amb in enumerate(a for a in v.ambitos('agri.rinde') if _cultivo(a) == str(cultivo))]


def poliza(campania: str, cultivo: str, tasa: float) -> dict:
    """Póliza de granizo para todos los lotes del cultivo, suma = costo por ha, prima a cosecha."""
    return {'id': -1, 'campania': campania, 'cultivo': cultivo, 'lotes': '', 'sumaHaUsd': None, 'tasaPct': tasa,
            'franquiciaPct': 0, 'formaPago': 'cosecha', 'fechaPago': None, 'dias': 45}
