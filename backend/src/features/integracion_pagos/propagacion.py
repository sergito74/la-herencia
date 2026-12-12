"""056 T011/T012: aplicar una decisión de `reglas.py` en todos los módulos en una sola transacción, registrarla como
propagación (lo que el sistema hizo solo) y poder deshacerla entera.

- Aplicar: imputaciones con `aplicaciones_pago.insertar_aplicaciones` (valida que ni el movimiento ni la factura queden
  sobre-aplicados), vínculo medio ↔ renglón y la orden a "Pagada" cuando están todos sus medios. Cada efecto queda en
  `IntegracionPropagacionesEfectos` con lo necesario para revertirlo.
- Idempotente: si el mismo evento sobre el mismo movimiento ya está aplicado, devuelve esa propagación.
- `simular=True`: calcula y devuelve la decisión sin escribir (corrida solo-mostrar, T036).
- Deshacer: verifica que cada efecto siga como lo dejó la propagación (si alguien lo cambió después → `Conflicto`,
  409); si la cuenta está cerrada a la fecha del movimiento pide confirmación (`CuentaCerrada`, 423).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from src.db.connection import execute_insert_returning_id, execute_write, fetch_all, fetch_one, integracion_pagos_transaction
from src.features.integracion_pagos.reglas import Decision, en_periodo_cerrado

ESTADO_POR_ACCION = {"aplicar": "Aplicada", "proponer": "Propuesta", "pendiente": "Pendiente", "nada": "SinEfecto"}


class Conflicto(Exception):
    """409: un efecto fue modificado después de la propagación."""


class CuentaCerrada(Exception):
    """423: toca el período cerrado de una cuenta y no vino la confirmación."""


@dataclass
class Origen:
    evento: str
    medio: str | None
    id_movimiento: int | None
    fecha: date | None = None
    id_contacto: int | None = None
    id_resumen: int | None = None


def _existente(origen: Origen) -> dict | None:
    if not (origen.medio and origen.id_movimiento):
        return None
    return fetch_one("SELECT IdPropagacion AS id FROM dbo.IntegracionPropagaciones WHERE Evento=? AND MedioOrigen=? "
                     "AND IdMovimientoOrigen=? AND Estado='Aplicada'", (origen.evento, origen.medio, origen.id_movimiento))


def _descartar_abiertas(origen: Origen) -> None:
    """Un movimiento tiene a lo sumo una pendiente/propuesta abierta: la nueva evaluación reemplaza a la anterior."""
    if not (origen.medio and origen.id_movimiento):
        return
    filtro = ("SELECT IdPropagacion FROM dbo.IntegracionPropagaciones WHERE Evento=? AND MedioOrigen=? "
              "AND IdMovimientoOrigen=? AND Estado IN ('Pendiente','Propuesta')")
    params = (origen.evento, origen.medio, origen.id_movimiento)
    execute_write(f"DELETE FROM dbo.IntegracionPropagacionesEfectos WHERE IdPropagacion IN ({filtro})", params)
    execute_write(f"DELETE FROM dbo.IntegracionPropagaciones WHERE IdPropagacion IN ({filtro})", params)


def _efecto(id_prop, modulo, accion, tabla, id_registro, valor_anterior=None, id_contacto=None, importe=None):
    execute_write("INSERT INTO dbo.IntegracionPropagacionesEfectos (IdPropagacion, Modulo, Accion, Tabla, IdRegistro, "
                  "ValorAnterior, IdContacto, Importe, Moneda) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Pesos')",
                  (id_prop, modulo, accion, tabla, id_registro,
                   json.dumps(valor_anterior, default=str) if valor_anterior is not None else None,
                   id_contacto, float(importe) if importe is not None else None))


def registrar(origen: Origen, decision: Decision, usuario: str, *, simular: bool = False) -> dict:
    """Aplica (o registra como propuesta/pendiente) la decisión. Devuelve `{idPropagacion, estado, motivo}`."""
    if simular:
        return {"idPropagacion": None, "estado": ESTADO_POR_ACCION[decision.accion], "motivo": decision.motivo,
                "imputaciones": decision.imputaciones, "idOrdenPago": decision.id_orden, "idMedio": decision.id_medio,
                "otrosMedios": decision.otros_medios}
    if decision.accion == "nada":  # no se registra: no hay nada que revisar (regla sin avisos internos, 11/12)
        return {"idPropagacion": None, "estado": "SinEfecto", "motivo": decision.motivo}
    with integracion_pagos_transaction():
        _descartar_abiertas(origen)
        ya = _existente(origen) if decision.accion == "aplicar" else None
        if ya:
            return {"idPropagacion": ya["id"], "estado": "Aplicada", "motivo": "Ya estaba aplicada"}
        estado = ESTADO_POR_ACCION[decision.accion]
        # punto de guardado: si aplicar falla, no queda una cabecera 'Aplicada' sin efectos que bloquee el renglón
        execute_write("SAVE TRANSACTION p056", ())
        id_prop = execute_insert_returning_id(
            "INSERT INTO dbo.IntegracionPropagaciones (Evento, MedioOrigen, IdMovimientoOrigen, IdOrdenPago, IdResumen, "
            "Estado, Motivo, Usuario) OUTPUT INSERTED.IdPropagacion VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (origen.evento, origen.medio, origen.id_movimiento, decision.id_orden, origen.id_resumen, estado,
             decision.motivo, usuario))
        if decision.accion == "proponer":
            for id_compra, importe in decision.imputaciones:  # se guardan para confirmar después; no se aplican
                _efecto(id_prop, "cuenta-corriente", "crear", "propuesta:AplicacionesPago", id_compra,
                        id_contacto=origen.id_contacto, importe=importe)
        elif decision.accion == "aplicar":
            try:
                _aplicar(id_prop, origen, decision, usuario)
            except Exception:
                execute_write("ROLLBACK TRANSACTION p056", ())
                raise
        return {"idPropagacion": id_prop, "estado": estado, "motivo": decision.motivo}


def _aplicar(id_prop: int, origen: Origen, decision: Decision, usuario: str) -> None:
    from src.features.aplicaciones_pago import repository as aplicaciones

    if decision.imputaciones:
        ids = aplicaciones.insertar_aplicaciones(
            origen.medio, origen.id_movimiento,
            [{"tipoDocumento": "CompraDeuda", "idDocumento": c, "importeAplicado": float(i)} for c, i in decision.imputaciones],
            usuario)
        for id_app, (_, importe) in zip(ids, decision.imputaciones, strict=True):
            execute_write("UPDATE dbo.AplicacionesPago SET IdPropagacion=? WHERE IdAplicacion=?", (id_prop, id_app))
            _efecto(id_prop, "cuenta-corriente", "crear", "AplicacionesPago", id_app, id_contacto=origen.id_contacto,
                    importe=importe)
    medios = ([(decision.id_orden, decision.id_medio)] if decision.id_medio else []) + list(decision.otros_medios)
    for id_orden, id_medio in medios:  # pago agrupado: un débito acredita varios medios (y órdenes)
        medio = fetch_one("SELECT Importe AS importe FROM dbo.OrdenesPago_Medios WHERE IdMedio=?", (id_medio,))
        id_vinculo = execute_insert_returning_id(
            "INSERT INTO dbo.OrdenesPago_MediosMovimientos (IdMedio, OrigenMovimiento, IdMovimiento, Importe, IdPropagacion) "
            "OUTPUT INSERTED.IdMedioMovimiento VALUES (?, ?, ?, ?, ?)",
            (id_medio, origen.medio, origen.id_movimiento, medio["importe"], id_prop))
        _efecto(id_prop, "orden-pago", "crear", "OrdenesPago_MediosMovimientos", id_vinculo, importe=medio["importe"])
    for id_orden in dict.fromkeys(o for o, _ in medios):
        _pagar_orden_si_completa(id_prop, id_orden)


def _pagar_orden_si_completa(id_prop: int, id_orden: int) -> None:
    faltan = fetch_one("SELECT COUNT(*) AS n FROM dbo.OrdenesPago_Medios m WHERE m.IdOrdenPago=? AND NOT EXISTS "
                       "(SELECT 1 FROM dbo.OrdenesPago_MediosMovimientos x WHERE x.IdMedio=m.IdMedio)", (id_orden,))
    orden = fetch_one("SELECT Estado AS estado, Version AS version FROM dbo.OrdenesPago WHERE IdOrdenPago=?", (id_orden,))
    if faltan["n"] == 0 and orden["estado"] == "Emitida":
        execute_write("UPDATE dbo.OrdenesPago SET Estado='Pagada', Version=Version+1, Modificado=SYSUTCDATETIME() "
                      "WHERE IdOrdenPago=? AND Estado='Emitida'", (id_orden,))
        _efecto(id_prop, "orden-pago", "cambiar-estado", "OrdenesPago", id_orden,
                {"Estado": "Emitida", "EstadoNuevo": "Pagada"})


def _corte(id_contacto: int | None) -> date | None:
    if not id_contacto:
        return None
    f = fetch_one("SELECT Corte AS corte FROM dbo.RevisionFichas WHERE IdContacto=? AND Estado IN "
                  "('cerrada','cerrada-con-excepcion')", (id_contacto,))
    if not (f and f["corte"]):
        return None
    c = f["corte"]  # el driver la devuelve como texto
    return date.fromisoformat(c[:10]) if isinstance(c, str) else (c.date() if hasattr(c, "date") else c)


def vista_previa(id_prop: int) -> dict:
    """Qué revertiría el deshacer, si toca una cuenta cerrada y qué efectos cambiaron después (sin escribir)."""
    prop = fetch_one("SELECT IdPropagacion AS id, Estado AS estado, MedioOrigen AS medio, IdMovimientoOrigen AS mov "
                     "FROM dbo.IntegracionPropagaciones WHERE IdPropagacion=?", (id_prop,))
    if not prop:
        raise LookupError("La propagación no existe")
    efectos = fetch_all("SELECT IdEfecto AS id, Modulo AS modulo, Accion AS accion, Tabla AS tabla, IdRegistro AS idRegistro, "
                        "ValorAnterior AS valorAnterior, IdContacto AS idContacto, Importe AS importe, "
                        "(SELECT m.IdOrdenPago FROM dbo.OrdenesPago_MediosMovimientos x JOIN dbo.OrdenesPago_Medios m "
                        "ON m.IdMedio=x.IdMedio WHERE e.Tabla='OrdenesPago_MediosMovimientos' AND x.IdMedioMovimiento=e.IdRegistro) "
                        "AS idOrden FROM dbo.IntegracionPropagacionesEfectos e WHERE IdPropagacion=? ORDER BY IdEfecto", (id_prop,))
    cambiados = [e for e in efectos if not _sigue_igual(id_prop, e)]
    cerradas = []
    fecha = _fecha_movimiento(prop["medio"], prop["mov"])
    for c in {e["idContacto"] for e in efectos if e["idContacto"]}:
        corte = _corte(c)
        if en_periodo_cerrado(fecha, corte):
            cerradas.append({"idContacto": c, "corte": str(corte)})
    return {"estado": prop["estado"], "efectos": efectos, "cambiadosDespues": cambiados, "cuentasCerradas": cerradas}


def _fecha_movimiento(medio: str | None, id_mov: int | None) -> date | None:
    from src.features.integracion_pagos import eventos

    return eventos.fecha_movimiento(medio, id_mov) if medio and id_mov else None


def _sigue_igual(id_prop: int, e: dict) -> bool:
    if e["tabla"] == "AplicacionesPago":
        r = fetch_one("SELECT Anulada AS anulada, IdPropagacion AS prop FROM dbo.AplicacionesPago WHERE IdAplicacion=?",
                      (e["idRegistro"],))
        return bool(r) and not r["anulada"] and r["prop"] == id_prop
    if e["tabla"] == "OrdenesPago_MediosMovimientos":
        return fetch_one("SELECT 1 AS x FROM dbo.OrdenesPago_MediosMovimientos WHERE IdMedioMovimiento=? AND IdPropagacion=?",
                         (e["idRegistro"], id_prop)) is not None
    if e["tabla"] == "OrdenesPago":
        nuevo = json.loads(e["valorAnterior"])["EstadoNuevo"]
        r = fetch_one("SELECT Estado AS estado FROM dbo.OrdenesPago WHERE IdOrdenPago=?", (e["idRegistro"],))
        return bool(r) and r["estado"] == nuevo
    return True  # propuestas: no se aplicaron


def deshacer(id_prop: int, usuario: str, *, confirmar_cuenta_cerrada: bool = False) -> dict:
    with integracion_pagos_transaction():
        vista = vista_previa(id_prop)
        if vista["estado"] == "Revertida":
            raise Conflicto("La propagación ya estaba revertida")
        if vista["cambiadosDespues"]:
            raise Conflicto("Algo de lo que hizo esta propagación se modificó después: revisalo antes de deshacer")
        if vista["cuentasCerradas"] and not confirmar_cuenta_cerrada:
            raise CuentaCerrada("Toca una cuenta cerrada a esa fecha: confirmá para deshacer")
        for e in reversed(vista["efectos"]):
            if e["tabla"] == "AplicacionesPago":
                execute_write("UPDATE dbo.AplicacionesPago SET Anulada=1, MotivoAnulacion=?, UsuarioAnulacion=?, "
                              "FechaAnulacion=SYSUTCDATETIME() WHERE IdAplicacion=? AND Anulada=0",
                              (f"056 deshacer propagación {id_prop}", usuario, e["idRegistro"]))
            elif e["tabla"] == "OrdenesPago_MediosMovimientos":
                execute_write("DELETE FROM dbo.OrdenesPago_MediosMovimientos WHERE IdMedioMovimiento=?", (e["idRegistro"],))
            elif e["tabla"] == "OrdenesPago":
                anterior = json.loads(e["valorAnterior"])["Estado"]
                execute_write("UPDATE dbo.OrdenesPago SET Estado=?, Version=Version+1, Modificado=SYSUTCDATETIME() "
                              "WHERE IdOrdenPago=?", (anterior, e["idRegistro"]))
        for e in vista["efectos"]:
            if e["tabla"] == "OrdenesPago_MediosMovimientos" and e.get("idOrden"):
                execute_write("UPDATE dbo.OrdenesPago SET Estado='Emitida', Version=Version+1, Modificado=SYSUTCDATETIME() "
                              "WHERE IdOrdenPago=? AND Estado='Pagada'", (e["idOrden"],))
        execute_write("UPDATE dbo.IntegracionPropagaciones SET Estado='Revertida', UsuarioReversion=?, "
                      "FechaReversion=SYSUTCDATETIME(), RequiereRevision=? WHERE IdPropagacion=?",
                      (usuario, 1 if vista["cuentasCerradas"] else 0, id_prop))
        return {"idPropagacion": id_prop, "estado": "Revertida", "requiereRevision": bool(vista["cuentasCerradas"])}


def total(imputaciones) -> Decimal:
    return sum((Decimal(str(i)) for _, i in imputaciones), Decimal(0))
