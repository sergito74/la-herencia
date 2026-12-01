"""Ejecutar desde el backend aislado con los candidatos de T087 y PYTHONPATH=. ."""
import os
import runpy
from pathlib import Path

audit = Path(__file__).resolve().parent
os.environ["T087_RUNNER"] = str(audit / "052-pruebas-aisladas.py")
path = audit / "t087-probe-resumenes-compras.py"
code = path.read_text(encoding="utf-8").replace(
    "def main(args):", "def main(args, plugins=()):"
).replace(
    "plugins=[Probe()]", "plugins=[*plugins, Probe()]"
).split('runpy.run_path(os.environ["T087_RUNNER"]')[0]
exec(compile(code, str(path), "exec"), {})
runpy.run_path(str(audit / "t087-probe-cuenta.py"), run_name="__main__")
