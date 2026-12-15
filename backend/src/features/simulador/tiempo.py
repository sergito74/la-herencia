"""Grilla de tiempo (B11): semana a semana las primeras 13 semanas, después mes a mes hasta el 30/06 de la última campaña."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

SEMANAS_CORTO = 13


@dataclass(frozen=True)
class Periodo:
    clave: str  # 'AAAA-Sww' (semana) o 'AAAA-MM' (mes)
    desde: date
    hasta: date  # inclusive
    tipo: str  # 'semana' | 'mes'
    campania: str


def campania_de(d: date) -> str:
    inicio = d.year if d.month >= 7 else d.year - 1
    return f'{inicio}/{inicio + 1}'


def fin_horizonte(desde: date, campanias: int) -> date:
    inicio = desde.year if desde.month >= 7 else desde.year - 1
    return date(inicio + campanias, 6, 30)


def _fin_de_mes(d: date) -> date:
    siguiente = date(d.year + (d.month == 12), d.month % 12 + 1, 1)
    return siguiente - timedelta(days=1)


def grilla(desde: date, campanias: int = 5) -> list[Periodo]:
    """Semanas de lunes a domingo desde `desde`; el tramo semanal termina el domingo de la semana 13 y el primer mes
    arranca al día siguiente (parcial si hace falta)."""
    fin = fin_horizonte(desde, campanias)
    out: list[Periodo] = []
    d = desde
    for _ in range(SEMANAS_CORTO):
        h = d + timedelta(days=6 - d.weekday())
        iso = d.isocalendar()
        out.append(Periodo(f'{iso[0]}-S{iso[1]:02d}', d, h, 'semana', campania_de(d)))
        d = h + timedelta(days=1)
    while d <= fin:
        h = min(_fin_de_mes(d), fin)
        out.append(Periodo(f'{d.year}-{d.month:02d}', d, h, 'mes', campania_de(d)))
        d = h + timedelta(days=1)
    return out


def periodo_de(periodos: list[Periodo], f: date) -> Periodo:
    """Lo vencido o anterior al inicio cae en el primer período."""
    if f <= periodos[0].hasta:
        return periodos[0]
    for p in periodos:
        if p.desde <= f <= p.hasta:
            return p
    return periodos[-1]


def meses_entre(a: date, b: date) -> float:
    return (b.year - a.year) * 12 + (b.month - a.month) + (b.day - a.day) / 30.0


def fecha_venta_grano(cultivo: str, campania: str, mes: int) -> date:
    """Día 15 del mes de venta del grano de la campaña: la cosecha 2026/2027 se vende en 2027 aunque sea en julio
    o después; solo la fina (trigo, cebada) que se vende en noviembre o diciembre cae en el primer año."""
    ini = int(campania[:4])
    fina = any(x in (cultivo or '').lower() for x in ('trigo', 'cebada'))
    return date(ini if fina and int(mes) >= 11 else ini + 1, int(mes), 15)
