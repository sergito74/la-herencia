"""Desde el backend candidato, repetir los casos FAILED de un registro de pytest."""

import re
import runpy
import sys
from pathlib import Path


registro = Path(sys.argv[1]).read_text(encoding="utf-8-sig")
casos = re.findall(r"^FAILED (\S+)", registro, re.MULTILINE)
if not casos:
    raise SystemExit("El registro no contiene casos FAILED.")

ejecutor = Path(__file__).with_name("t087-suite-sondas.py").resolve()
sys.argv = [str(ejecutor), "--tb=line", "--show-capture=no", *casos]
runpy.run_path(str(ejecutor), run_name="__main__")
