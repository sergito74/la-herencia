"""057 Simulador: campos nuevos de pólizas y líneas de crédito.

Pólizas: tipo de franquicia (deducible / no deducible), inicio de la cobertura, recargo por pagar a cosecha y t/ha del canje.
Líneas: recargo sobre el precio de contado, comisión de otorgamiento y sistema de amortización (al vencimiento, francés, alemán).

Uso desde backend: .venv/Scripts/python.exe -m scripts.sim_polizas_lineas_campos_057
Solo WC: backup COPY_ONLY verificado antes del DDL. Solo agrega columnas con valor por defecto; re-corrible.
"""

from __future__ import annotations

import pyodbc

from src.db.connection import CONNECTION_STRING, _assert_target_is_wc
from src.features.vinculos.backup import backup_verificado

COLUMNAS = [
    ('SimPoliza', 'TipoFranquicia', "varchar(15) NOT NULL CONSTRAINT DF_SimPoliza_TipoFranquicia DEFAULT 'deducible' "
                                    "CONSTRAINT CK_SimPoliza_TipoFranquicia CHECK (TipoFranquicia IN ('deducible','no_deducible'))"),
    ('SimPoliza', 'InicioCobertura', 'date NULL'),
    ('SimPoliza', 'RecargoPct', 'decimal(9,4) NOT NULL CONSTRAINT DF_SimPoliza_Recargo DEFAULT 0'),
    ('SimPoliza', 'CanjeTHa', 'decimal(9,4) NULL'),
    ('SimLineaCredito', 'RecargoContadoPct', 'decimal(9,4) NOT NULL CONSTRAINT DF_SimLineaCredito_Recargo DEFAULT 0'),
    ('SimLineaCredito', 'ComisionPct', 'decimal(9,4) NOT NULL CONSTRAINT DF_SimLineaCredito_Comision DEFAULT 0'),
    ('SimLineaCredito', 'Amortizacion', "varchar(10) NOT NULL CONSTRAINT DF_SimLineaCredito_Amortizacion DEFAULT 'vencimiento' "
                                        "CONSTRAINT CK_SimLineaCredito_Amortizacion CHECK (Amortizacion IN ('vencimiento','frances','aleman'))"),
]


def main() -> None:
    _assert_target_is_wc()
    with pyodbc.connect(CONNECTION_STRING, autocommit=True) as cn:
        cur = cn.cursor()
        faltan = [c for c in COLUMNAS if cur.execute('SELECT COL_LENGTH(?, ?)', (f'dbo.{c[0]}', c[1])).fetchone()[0] is None]
        if not faltan:
            print('Las columnas ya existen: nada que hacer.')
            return
        print(backup_verificado('simulador_057_campos'))
        for tabla, col, tipo in faltan:
            cur.execute(f'ALTER TABLE dbo.{tabla} ADD {col} {tipo}')
            print(f'Agregada {tabla}.{col}')


if __name__ == '__main__':
    main()
