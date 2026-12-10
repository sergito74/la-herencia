"""054: tabla de coordenadas por lote para la versión del informe para aseguradora (Sergio, 10/12/2026).
Carga inicial desde los planos de Dropbox/La Herencia/Planos/Seguros (el plano más nuevo manda). Re-corrible."""
from __future__ import annotations

import glob
import re
import sys

import pdfplumber
import pyodbc

sys.path.insert(0, ".")
from src.db.connection import CONNECTION_STRING, _assert_target_is_wc  # noqa: E402
from src.features.vinculos.backup import backup_verificado  # noqa: E402

CARPETA = r"C:/Users/Sergio/Dropbox/La Herencia/Planos/Seguros"
PAT = re.compile(r"^(\S+)\s+[\d,]+\s*(?:ha|Has)\.?\s.*?(\d+)°\s*(\d+)'\s*([\d.,]+)\"\s*S\s+(\d+)°\s*(\d+)'\s*([\d.,]+)\"\s*O",
                 re.M | re.I)
DDL = """IF OBJECT_ID('dbo.LotesCoordenadas') IS NULL
CREATE TABLE dbo.LotesCoordenadas (
    IdLote int NOT NULL PRIMARY KEY REFERENCES dbo.Lotes(IdLote),
    Latitud decimal(9,6) NOT NULL, Longitud decimal(9,6) NOT NULL,
    Fuente nvarchar(120) NULL, FechaActualizado datetime2 NOT NULL DEFAULT SYSDATETIME())"""


def _grados(g, m, s) -> float:
    return -(int(g) + int(m) / 60 + float(s.replace(",", ".")) / 3600)


def _campania(nombre: str) -> str:
    m = re.search(r"(\d\d) ?- ?(\d\d)\.pdf$", nombre)
    return m.group(1) if m else "00"


def leer_planos() -> dict[str, tuple[float, float, str]]:
    coords: dict[str, tuple[float, float, str]] = {}
    for f in sorted(glob.glob(CARPETA + "/*.pdf"), key=lambda x: _campania(x)):  # el más nuevo pisa
        texto = "\n".join(p.extract_text() or "" for p in pdfplumber.open(f).pages)
        for m in PAT.findall(texto):
            coords[m[0].upper()] = (_grados(*m[1:4]), _grados(*m[4:7]), f.replace("\\", "/").split("/")[-1])
    return coords


def main() -> None:
    _assert_target_is_wc()
    coords = leer_planos()
    print("Backup:", backup_verificado("pre_lotes_coordenadas_054"))
    with pyodbc.connect(CONNECTION_STRING) as conn:
        cur = conn.cursor()
        if cur.execute("SELECT DB_NAME()").fetchone()[0] != "WC":
            raise RuntimeError("Solo WC")
        cur.execute(DDL)
        lotes = {n.upper(): i for i, n in cur.execute("SELECT IdLote, [Numero Lote] FROM dbo.Lotes").fetchall()}
        sin = []
        for nombre, (la, lo, fuente) in coords.items():
            idl = lotes.get(nombre)
            if idl is None:
                sin.append(nombre)
                continue
            cur.execute("MERGE dbo.LotesCoordenadas T USING (SELECT ? AS IdLote) S ON T.IdLote = S.IdLote "
                        "WHEN MATCHED THEN UPDATE SET Latitud = ?, Longitud = ?, Fuente = ?, FechaActualizado = SYSDATETIME() "
                        "WHEN NOT MATCHED THEN INSERT (IdLote, Latitud, Longitud, Fuente) VALUES (?, ?, ?, ?);",
                        idl, la, lo, fuente, idl, la, lo, fuente)
        conn.commit()
        print("Cargados:", cur.execute("SELECT COUNT(*) FROM dbo.LotesCoordenadas").fetchone()[0], "· sin lote en el sistema:", sin)
        print("Lotes sin coordenadas:", [n for n, in cur.execute(
            "SELECT [Numero Lote] FROM dbo.Lotes L WHERE NOT EXISTS (SELECT 1 FROM dbo.LotesCoordenadas C WHERE C.IdLote = L.IdLote) "
            "ORDER BY IdLote").fetchall()])


if __name__ == "__main__":
    main()
