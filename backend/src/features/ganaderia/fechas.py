"""052 FR-025 (T047): fechas de negocio de Ganadería como día calendario, con un único normalizador.

Reusa `tesoreria.excel_import.normalizar_fecha` (celda fecha/hora, `date`, dd/mm/aaaa, dd/mm/aa, ISO con o sin
hora). Una fecha inválida devuelve None y la fila cuenta como incompleta. Los rangos de consulta son
`>= inicio` y `< medianoche siguiente al último día`; el 31/12/9999 es "sin límite superior".
"""

from __future__ import annotations

import calendar
from datetime import date, datetime, timedelta

from src.features.tesoreria.excel_import import normalizar_fecha

__all__ = ["normalizar_fecha", "rango_consulta", "mes_de_cierre", "iso"]


def rango_consulta(desde: date, hasta: date) -> tuple[datetime, datetime | None]:
    """[desde 00:00, día siguiente a `hasta` 00:00); None = sin límite superior (31/12/9999)."""
    inicio = datetime(desde.year, desde.month, desde.day)
    if hasta >= date.max:
        return inicio, None
    return inicio, datetime(hasta.year, hasta.month, hasta.day) + timedelta(days=1)


def mes_de_cierre(fecha_cierre: date) -> tuple[date, date]:
    """Primer y último día del mes del cierre (los precios se toman del mes completo, R10/R11)."""
    ultimo = calendar.monthrange(fecha_cierre.year, fecha_cierre.month)[1]
    return date(fecha_cierre.year, fecha_cierre.month, 1), date(fecha_cierre.year, fecha_cierre.month, ultimo)


def iso(valor) -> str | None:
    d = normalizar_fecha(valor)
    return d.isoformat() if d else None
