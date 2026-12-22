"""058 US3: saldo en acopio = entregado − liquidado; lo liquidado de más se marca."""
from src.features.entregas_granos import acopio


def test_saldo_y_exceso(monkeypatch):
    monkeypatch.setattr(acopio, "_campania", lambda i: "2026/2027")
    monkeypatch.setattr(acopio, "_nombres_grano", lambda: {5: "Trigo", 2: "Maiz"})
    monkeypatch.setattr(acopio, "_entregado", lambda comp, i: {5: {"kg": 58461}} if comp == "Cargill" else {})
    monkeypatch.setattr(acopio, "_liquidado", lambda c, camp: {5: {"kg": 30000}, 2: {"kg": 100}} if c == 258 else {})
    s = {(r["acopiador"], r["grano"]): r for r in acopio.saldos(32)}
    assert s[("cargill", "Trigo")]["saldo"] == 28461 and not s[("cargill", "Trigo")]["excedido"]
    assert s[("cargill", "Maiz")]["excedido"] and s[("cargill", "Maiz")]["saldo"] == -100
    assert not any(a == "guazzaroni" for a, _ in s)


def test_campania_inexistente(monkeypatch):
    monkeypatch.setattr(acopio, "_campania", lambda i: None)
    assert acopio.saldos(999) == []
