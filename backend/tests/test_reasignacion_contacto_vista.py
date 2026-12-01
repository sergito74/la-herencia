"""Verifica la reasignación de contacto en la vista completa de LocalDB."""


def test_override_de_reasignacion_se_refleja_en_la_vista(consulta_vista_cuenta):
    def contacto():
        fila, = consulta_vista_cuenta(
            "SELECT IdContacto FROM dbo.vw_MovimientosCuenta_Base WHERE Origen = ? AND IdOrigen = ?",
            ("Banco Nacion", 1),
        )
        return fila["IdContacto"]

    assert contacto() == 373
    consulta_vista_cuenta(
        "INSERT dbo.ReasignacionesContacto VALUES (?, ?, ?, ?)",
        (1, "Banco Nacion", 1, 503),
    )
    assert contacto() == 503
    consulta_vista_cuenta(
        "INSERT dbo.ReasignacionesContacto VALUES (?, ?, ?, ?)",
        (2, "Banco Nacion", 1, 700),
    )
    assert contacto() == 700
    consulta_vista_cuenta("DELETE dbo.ReasignacionesContacto WHERE IdOrigen = ?", (1,))
    assert contacto() == 373
