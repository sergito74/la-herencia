from datetime import date

from src.features.tesoreria import inversiones as iv


def test_ejercicio_va_del_01_04_al_31_03():
    assert iv.ejercicio(date(2026, 3, 31)) == "2025/26"
    assert iv.ejercicio(date(2026, 4, 1)) == "2026/27"


def test_pares_conocidos_cierran(monkeypatch):
    manual = next(iter(iv.PARES_BNA_MANUALES.items()))
    bna = [
        {"id": manual[0], "fecha": date(2025, 1, 1), "comp": 1, "importe": -1000},
        {"id": manual[1], "fecha": date(2025, 2, 1), "comp": 2, "importe": 1100},
        {"id": 3, "fecha": date(2025, 1, 2), "comp": 3, "importe": -2000},
        {"id": 4, "fecha": date(2025, 2, 2), "comp": 3, "importe": 2200},
    ]
    galicia = [
        {"id": 5, "fecha": date(2025, 1, 3), "importe": -3000},
        {"id": 6, "fecha": date(2025, 2, 3), "importe": 3300},
    ]
    monkeypatch.setattr(iv, "fetch_all", lambda sql, *args: bna if "Movimientos BNA" in sql else galicia)
    plazos = iv.plazos_fijos()
    assert [(p["idVuelta"], p["rendimiento"], p["estado"]) for p in plazos] == [
        (6, 300, "cobrado"), (4, 200, "cobrado"), (manual[1], 100, "cobrado"),
    ]
