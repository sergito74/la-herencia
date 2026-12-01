import sys
from unittest.mock import Mock

import pytest

from scripts import crear_usuario
from src.auth.passwords import verify_password


@pytest.fixture
def alta_campo(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["crear_usuario", "--usuario", "campo_prueba", "--rol", "Campo"])
    monkeypatch.setattr(crear_usuario, "_assert_target_is_wc", Mock())
    monkeypatch.setattr(crear_usuario, "getpass", Mock(side_effect=["clave-sintetica", "clave-sintetica"]))
    consulta = Mock(side_effect=[{"IdRol": 4}, None])
    escritura = Mock()
    monkeypatch.setattr(crear_usuario, "fetch_one", consulta)
    monkeypatch.setattr(crear_usuario, "execute_write", escritura)
    return consulta, escritura


def test_alta_campo_desde_terminal(alta_campo, capsys):
    consulta, escritura = alta_campo
    crear_usuario.main()

    assert consulta.call_args_list[0].args[1] == ("Campo",)
    sql, (usuario, password_hash, nombre, rol) = escritura.call_args.args
    assert sql.startswith("INSERT")
    assert (usuario, nombre, rol) == ("campo_prueba", None, 4)
    assert verify_password("clave-sintetica", password_hash)
    assert "clave-sintetica" not in capsys.readouterr().out


def test_alta_campo_preserva_usuario_existente(alta_campo):
    consulta, escritura = alta_campo
    consulta.side_effect = [{"IdRol": 4}, {"IdUsuario": 10}]
    with pytest.raises(SystemExit, match="1"):
        crear_usuario.main()
    escritura.assert_not_called()


def test_alta_campo_rechaza_clave_por_argumento(alta_campo):
    consulta, escritura = alta_campo
    sys.argv.extend(["--password", "clave-sintetica"])
    with pytest.raises(SystemExit, match="2"):
        crear_usuario.main()
    consulta.assert_not_called()
    escritura.assert_not_called()
