r"""San Justo (5671), 17/12/2026, pedido de Sergio: la transferencia Galicia 3477 ($ 347.456,57) cubría la factura de
pastaje de septiembre (0002-00000008) con 1 centavo de más, y la de octubre (0002-00000009) se cobró con 1 centavo de
menos. Se anula la aplicación 31096 y se reparte la misma transferencia: $ 347.456,56 a septiembre y $ 0,01 a octubre.
Solo cambia la imputación: el total cobrado de San Justo queda igual. Idempotente."""
from src.db.connection import _assert_target_is_wc, execute_write, fetch_one
from src.features.pastaje.repository import cobrado, saldo_documento

USUARIO = "Claude (17/12/2026)"


def saldos():
    return {i: round(float(saldo_documento(i)["total"] - cobrado([i])[i]), 2) for i in (1, 2)}


def main():
    _assert_target_is_wc()
    antes = saldos()
    print("Saldos antes:", antes)
    vieja = fetch_one("SELECT Anulada FROM dbo.AplicacionesPago WHERE IdAplicacion=31096")
    if vieja and not vieja["Anulada"]:
        execute_write("UPDATE dbo.AplicacionesPago SET Anulada=1, MotivoAnulacion=?, UsuarioAnulacion=?, FechaAnulacion=SYSDATETIME() "
                      "WHERE IdAplicacion=31096 AND Anulada=0",
                      ("Centavo de más: se reparte entre septiembre y octubre (pedido de Sergio 17/12/2026)", USUARIO))
        for id_doc, imp in ((1, 347456.56), (2, 0.01)):
            execute_write("INSERT INTO dbo.AplicacionesPago (OrigenMovimiento,IdMovimientoOrigen,TipoDocumento,IdDocumentoAplicado,"
                          "ImporteAplicado,Usuario,Origen) VALUES ('galicia',3477,'Pastaje',?,?,?,'manual')", (id_doc, imp, USUARIO))
    despues = saldos()
    print("Saldos después:", despues)
    if despues != {1: 0.0, 2: 0.0}:
        raise SystemExit("Los saldos no quedaron en cero: revisar.")


if __name__ == "__main__":
    main()
