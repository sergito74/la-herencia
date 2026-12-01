import os
import runpy
from unittest.mock import patch
import pytest

counts = []
original = pytest.main

def main(args):
    from src.features.tarjetas_resumenes import repository as resumen
    from src.features.compras import repository as compras
    from src.features.imputacion import tamiz_repository, repository as imputacion

    from src.features.ordenes import documentos_contratista as dc

    def contar(sql, params):
        assert "SELECT COUNT(*) AS total FROM dbo.Tarjetas_Resumenes" in sql
        assert params == (4,), params
        counts.append(params)
        return {"total": 1}

    class Probe:
        @pytest.hookimpl(wrapper=True)
        def pytest_runtest_call(self, item):
            if item.name.startswith("test_search_resumenes_diferencia_"):
                with patch.object(resumen, "fetch_one", contar), patch.object(resumen, "get_compensaciones", return_value={430: {"creditoAplicado": 0, "saldoPendiente": 0, "creditoDisponible": 0, "compensaciones": []}}):
                    return (yield)
            if item.name in {
                "test_post_compra_alta_exitosa_calcula_totales",
                "test_post_compra_dolares_calcula_bloque_pesificado",
                "test_put_compra_con_lock_valido_recalcula_totales",
                "test_documento_duplicado_bloquea_edicion_pero_no_contra_si_misma",
            }:
                with patch.object(tamiz_repository, "compra_en_alcance", return_value=False), patch.object(compras, "get_id_centro_costo_por_nombre", return_value=1), patch.object(compras, "get_id_destino_por_nombre", return_value=2), patch.object(compras, "get_id_campania_por_nombre", return_value=3):
                    return (yield)
            if item.name in {"test_post_compra_dolares_sin_tipo_de_cambio_es_400", "test_post_compra_referencia_invalida_es_400"}:
                with patch.object(compras, "buscar_documento_duplicado", return_value=None):
                    return (yield)
            if item.name in {"test_agregar_documento_relacionado", "test_quitar_documento_relacionado"}:
                with patch.object(imputacion, "nombre_usuario", return_value="Auditoria 052"), patch.object(dc, "_tipo", return_value={"tipo": "Factura"}):
                    return (yield)
            return (yield)

    result = original(args, plugins=[Probe()])
    print(f"Consultas de conteo verificadas: {len(counts)}")
    return result

pytest.main = main
runpy.run_path(os.environ["T087_RUNNER"], run_name="__main__")


