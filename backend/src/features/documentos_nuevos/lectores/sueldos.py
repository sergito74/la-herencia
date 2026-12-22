"""Recibos mensuales del estudio: lectura por página, control al centavo y carga sin pagos."""
from __future__ import annotations

import io
import os
import re
import subprocess
import unicodedata
from calendar import monthrange
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

import pdfplumber

from src.db.connection import fetch_all, execute_insert_returning_id, reconciliation_transaction
from src.features.remuneraciones import repository as remuneraciones

CUIT_GIAMIGLI = "30712114602"
CUIT_LUCY = "27048620944"
CUITS_EMPLEADOR = {CUIT_GIAMIGLI, CUIT_LUCY}
MESES = ("Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre")
COLUMNAS = {
    "0010": "Sueldo basico", "0015": "Sueldo basico", "0017": "Sueldo basico", "0004": "Sueldo basico",
    "0084": "Ajuste", "0199": "Vacaciones", "0298": "Aguinaldo", "0077": "Bonificacion adicional",
    # 06/11/2026: jornal de eventuales: días trabajados, ajuste, SAC y vacaciones proporcionales
    "0012": "Sueldo basico", "0024": "Ajuste", "0203": "Aguinaldo", "0204": "Vacaciones",
    "0071": "Vacaciones", "0123": "Dia Gremio", "0154": "Antiguedad", "0200": "Antiguedad",
    "0166": "Ajuste No Remunerativo", "0401": "Ajuste No Remunerativo", "0800": "Redondeo",
    "0300": "Jubilacion", "0302": "Ley 19032", "0310": "Obra Social", "0315": "Obra Social Acuerdos",
    "0322": "Aporte Sindical", "0324": "Servicio de Sepelio", "0335": "Obra Social",
}
DEDUCCIONES = {"0300", "0302", "0310", "0315", "0322", "0324", "0335"}
MONTO = r"-?\d[\d.]*,\d{2}"


def numero(s):
    return Decimal(s.replace(".", "").replace(",", "."))


def reconoce(texto: str) -> bool:
    limpio = texto.replace("-", "").replace(" ", "")
    propio = any(c in limpio for c in CUITS_EMPLEADOR)
    if not propio:
        return False
    if "Resumen de Sueldos" in texto:
        return True
    if CUIT_GIAMIGLI in limpio and "C.U.I.T. EMPRESA:" in texto and "SUELDO NETO" in texto:
        return True
    # Formato "RECIBO DE REMUNERACIONES" (casas particulares y recibos viejos de Giamigli: columnas duplicadas)
    if "RECIBO DE REMUNERACIONES" in texto and "NETO" in texto:
        return True
    # 22/12/2026: recibo electrónico de ARCA (casas particulares) con texto, no escaneado
    if "Datos del empleador" in texto and "Datos del trabajador" in texto and "Recibo de sueldo" in texto:
        return True
    return False


def leer_pagina(texto: str) -> dict:
    if "Datos del empleador" in texto and "Datos del trabajador" in texto:
        return _leer_pagina_arca(texto)
    if "RECIBO DE REMUNERACIONES" in texto and "C.U.I.T. EMPRESA:" not in texto:
        return _leer_pagina_casas_particulares(texto)
    empresa = re.search(r"C\.U\.I\.T\. EMPRESA:\s*([\d-]+)", texto)
    if not empresa or empresa[1].replace("-", "") != CUIT_GIAMIGLI:
        raise ValueError("El recibo no corresponde a Giamigli")
    cab = re.search(r"^Mensual (\d{2}) (\d{4}) (.+?) (\d{8}) \$", texto, re.M)
    cuil = re.search(r"(\d{2}-\d{8}-\d)\s*/", texto)
    neto = re.search(r"SUELDO NETO \$ (" + MONTO + r")", texto)
    if not cab or not cuil or not neto:
        raise ValueError("No se reconoce el empleado, período o neto del recibo")
    mes, anio = int(cab[1]), int(cab[2])
    if not 1 <= mes <= 12:
        raise ValueError("Mes inválido")
    valores, suma = {}, Decimal("0")
    for codigo, resto in re.findall(r"^(\d{4}) (.+)$", texto, re.M):
        montos = re.findall(MONTO, resto)
        if codigo not in COLUMNAS or not montos:
            raise ValueError(f"Concepto de sueldo sin reconocer: {codigo}")
        valor = numero(montos[-1])
        if (codigo in DEDUCCIONES and valor > 0) or (codigo not in DEDUCCIONES and valor < 0):
            raise ValueError(f"Signo no reconocido en el concepto {codigo}")
        columna = COLUMNAS[codigo]
        valores[columna] = valores.get(columna, Decimal("0")) + abs(valor)
        suma += valor
    if not valores or suma != numero(neto[1]):
        raise ValueError("Los conceptos del recibo no cierran al centavo contra el neto")
    return {"cuil": cuil[1].replace("-", ""), "nombre": cab[3], "mes": mes, "anio": anio,
            "periodo": f"{MESES[mes-1]} {anio}", "neto": suma, "valores": valores,
            "fecha": datetime(anio, mes, monthrange(anio, mes)[1])}


def _leer_pagina_casas_particulares(texto: str) -> dict:
    periodo = re.search(r"Per.odo:\s*Mensual\s*(\d{2})/(\d{4})", texto)
    empleado = re.search(r"\d{5}\s+([A-Z\s]+?)\s+(\d{2}-\d{8}-\d)", texto)
    neto = re.search(r"NETO\s+([\d.]+,\d{2})", texto)
    if not periodo or not empleado or not neto:
        raise ValueError("No se reconoce período, empleado o neto del recibo de casas particulares")
    mes, anio = int(periodo[1]), int(periodo[2])
    if not 1 <= mes <= 12:
        raise ValueError("Mes inválido")
    valores, suma = {}, Decimal("0")
    for linea in texto.split("\n"):
        izq = linea[:len(linea)//2].strip()
        m = re.match(r"^(\d{4})\s+(.+)$", izq)
        if m:
            codigo, resto = m[1], m[2]
            montos = re.findall(MONTO, resto)
            if codigo not in COLUMNAS or not montos:
                raise ValueError(f"Concepto de sueldo sin reconocer: {codigo}")
            valor = numero(montos[-1])
            if codigo in DEDUCCIONES:
                valor = -abs(valor)
            columna = COLUMNAS[codigo]
            valores[columna] = valores.get(columna, Decimal("0")) + abs(valor)
            suma += valor
    if not valores or suma != numero(neto[1]):
        raise ValueError("Los conceptos del recibo no cierran al centavo contra el neto")
    return {"cuil": empleado[2].replace("-", ""), "nombre": empleado[1].strip(), "mes": mes, "anio": anio,
            "periodo": f"{MESES[mes-1]} {anio}", "neto": suma, "valores": valores,
            "fecha": datetime(anio, mes, monthrange(anio, mes)[1])}


def leer(pdf: bytes) -> list[dict]:
    with pdfplumber.open(io.BytesIO(pdf)) as doc:
        if not 1 <= len(doc.pages) <= 50:
            raise ValueError("Cantidad de páginas de recibos fuera de lo esperado")
        textos = [(i, p.extract_text() or "", bool(p.images)) for i, p in enumerate(doc.pages)]
    recibos, copias = [], {}
    for i, texto, tiene_imagen in textos:
        escaneado = len(texto.strip()) <= 20
        if escaneado:
            if not tiene_imagen:
                continue
            texto = _texto_escaneado(pdf, i)
        try:
            recibo = leer_pagina(texto)
        except ValueError:
            if not escaneado or "Datos del empleador" not in texto or "Datos del trabajador" not in texto:
                raise
            recibo = _leer_pagina_arca(texto, _texto_escaneado(pdf, i, alto_contraste=True))
        numero_arca = recibo.pop("numeroArca", None)
        if numero_arca is not None:
            anterior = copias.get(numero_arca)
            if anterior is not None:
                if anterior != recibo:
                    raise ValueError("Las copias del recibo de ARCA tienen datos distintos.")
                continue
            copias[numero_arca] = recibo
        recibos.append(dict(recibo, pagina=i))
    if not recibos:
        raise ValueError("El documento no contiene páginas con texto de recibos")
    if len({r["periodo"] for r in recibos}) != 1:
        raise ValueError("El paquete contiene períodos distintos")
    return recibos


def _texto_escaneado(pdf: bytes, pagina: int, *, alto_contraste: bool = False) -> str:
    import pypdfium2 as pdfium

    windows = os.environ.get("SystemRoot")
    if not windows:
        raise ValueError("El reconocimiento de recibos escaneados requiere Windows.")
    powershell = Path(windows) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    script = Path(__file__).with_name("ocr_recibo.ps1")
    with TemporaryDirectory(prefix="recibo-ocr-") as temporal, pdfium.PdfDocument(pdf) as doc:
        imagen = Path(temporal) / "recibo.png"
        pagina_pdf = doc[pagina]
        escala = min(4, 3600 / max(pagina_pdf.get_size()))
        bitmap = pagina_pdf.render(scale=escala)
        try:
            pixels = bitmap.to_pil()
            if alto_contraste:
                # Una segunda lectura rescata centavos junto a líneas o sombras del papel.
                pixels = pixels.convert("L").point(lambda px: 0 if px < 145 else 255)
            pixels.save(imagen)
        finally:
            bitmap.close()
            pagina_pdf.close()
        try:
            resultado = subprocess.run(
                [str(powershell), "-NoProfile", "-NonInteractive", "-File", str(script), str(imagen)],
                capture_output=True, encoding="utf-8", timeout=15, check=True,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise ValueError("No se pudo reconocer el texto del recibo escaneado.") from exc
    return resultado.stdout


def _texto_normalizado(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()


def _leer_pagina_arca(texto: str, texto_importes: str | None = None) -> dict:
    normal = _texto_normalizado(texto)
    anterior, trabajador = normal.split("datos del trabajador", 1)
    empleador = anterior.split("datos del empleador", 1)[1]
    cuit = re.search(r"\bcuil o cuit\s*([\d-]{11,13})\b", empleador) or re.search(r"\b(\d{2}-\d{8}-\d)\b", empleador)
    if not cuit or cuit[1].replace("-", "") != CUIT_LUCY:
        raise ValueError("El recibo de casas particulares no corresponde al empleador registrado.")
    periodo = re.search(r"liquidacion correspondiente al periodo\s+([a-z]+)\s+(\d{4})", empleador) or \
        re.search(r"liquidacion correspondiente al periodo\s+([a-z]+)\s+(\d{4})", anterior)
    persona = re.search(r"cuil o cuit\s*([\d-]{11,13})\s*nombre y apellido\s*([^\n]+)", trabajador) or \
        re.search(r"^(\d{2}-\d{8}-\d) (.+?) \d{2}/\d{2}/\d{4}", trabajador, re.M)
    comprobante = re.search(r"numero de recibo\s*(\d+)\b", anterior) or \
        re.search(r"numero de recibo[^\n]*\n\s*(\d{10,})\b", anterior)
    if not periodo or not persona or not comprobante or len(persona[1].replace("-", "")) != 11:
        raise ValueError("No se reconoce período, empleado o número del recibo de ARCA.")
    meses = [mes.lower() for mes in MESES]
    if periodo[1] not in meses:
        raise ValueError("No se reconoce el mes del recibo de ARCA.")
    mes, anio = meses.index(periodo[1]) + 1, int(periodo[2])
    if re.search(r"^remuneracion \$ " + MONTO, normal, re.M):
        return _arca_en_linea(normal, persona, mes, anio, comprobante[1])
    patron_detalle = r"^remuneracion\s*\nantiguedad\s*\notros\s*\ntotal\s*\n(.*?)^(?:son )?pesos\b"
    conceptos = re.search(patron_detalle, normal, re.M | re.S)
    importes = re.search(patron_detalle, _texto_normalizado(texto_importes), re.M | re.S) if texto_importes else conceptos
    montos = re.findall(r"^[ \t]*(" + MONTO + r")[ \t]*$", importes[1], re.M) if importes else []
    if not conceptos or len(montos) != 4:
        raise ValueError("No se reconocen los conceptos o importes del recibo de ARCA.")
    basico, antiguedad, otros, neto = map(numero, montos)
    if min(basico, antiguedad, otros) < 0 or basico + antiguedad + otros != neto:
        raise ValueError("Los conceptos del recibo no cierran al centavo contra el neto")
    return {
        "cuil": persona[1].replace("-", ""), "nombre": persona[2].strip().title(),
        "mes": mes, "anio": anio, "periodo": f"{MESES[mes - 1]} {anio}", "neto": neto,
        "fecha": datetime(anio, mes, monthrange(anio, mes)[1]),
        "valores": {"Sueldo basico": basico, "Antiguedad": antiguedad, "Ajuste": otros},
        "numeroArca": comprobante[1],
    }


def _arca_en_linea(normal: str, persona, mes: int, anio: int, comprobante: str) -> dict:
    """Formato con texto (12/2026): `Concepto $ importe` por renglón, con SAC cuando corresponde."""
    detalle = normal.split("\ndetalle\n", 1)[-1].split("son pesos", 1)[0]
    columnas = {"remuneracion": "Sueldo basico", "antiguedad": "Antiguedad", "otros": "Ajuste",
                "sueldo anual complementario (sac)": "Aguinaldo"}
    valores, total = {}, None
    for concepto, monto in re.findall(r"^(.+?) \$ (" + MONTO + r")$", detalle, re.M):
        if concepto == "total":
            total = numero(monto)
        elif concepto in columnas:
            valores[columnas[concepto]] = valores.get(columnas[concepto], Decimal("0")) + numero(monto)
        else:
            raise ValueError(f"Concepto de sueldo sin reconocer: {concepto}")
    if total is None or not valores or min(valores.values()) < 0 or sum(valores.values()) != total:
        raise ValueError("Los conceptos del recibo no cierran al centavo contra el neto")
    return {
        "cuil": persona[1].replace("-", ""), "nombre": persona[2].strip().title(),
        "mes": mes, "anio": anio, "periodo": f"{MESES[mes - 1]} {anio}", "neto": total,
        "fecha": datetime(anio, mes, monthrange(anio, mes)[1]), "valores": valores, "numeroArca": comprobante,
    }


def empleados_y_existentes(recibos: list[dict]) -> list[dict]:
    preparados, vistos = [], set()
    for recibo in recibos:
        personas = fetch_all("SELECT IdContacto AS id, [Razon Social] AS nombre FROM dbo.Contactos "
                             "WHERE [Tipo Contacto] = 'Empleado' AND "
                             "REPLACE(REPLACE([CUIT/CUIL], '-', ''), ' ', '') = ?", (recibo["cuil"],))
        if len(personas) != 1:
            raise ValueError(f"No se identifica un único empleado para {recibo['nombre']}")
        persona = personas[0]
        clave = (persona["id"], recibo["mes"], recibo["anio"])
        if clave in vistos:
            raise ValueError("El PDF contiene más de un recibo mensual para la misma persona")
        vistos.add(clave)
        # Reconoce también el período heredado dd/mm/aaaa. No elimina ni pisa diferencias.
        filas = fetch_all("SELECT IdSalario AS id, [Periodo liquidado] AS periodo, "
                          + remuneraciones._IMPORTE_SQL + " AS neto FROM dbo.Remuneraciones r "
                          "WHERE IdContacto = ? AND ([Periodo liquidado] = ? OR [Periodo liquidado] LIKE ?)",
                          (persona["id"], recibo["periodo"], f"%/{recibo['mes']:02d}/{recibo['anio']}"))
        if len(filas) > 1 or (filas and Decimal(str(filas[0]["neto"])).quantize(Decimal("0.01")) != recibo["neto"]):
            raise ValueError(f"Hay una liquidación distinta o duplicada de {persona['nombre']} para {recibo['periodo']}")
        preparados.append({**recibo, "contacto": persona["id"], "empleado": persona["nombre"],
                           "existente": filas[0]["id"] if filas else None})
    return preparados


def cargar(pdf: bytes, ruta_paquete: str, *, recibos: list[dict] | None = None) -> dict:
    """El llamador guarda el paquete original; los recibos individuales nunca pisan archivos existentes."""
    import pypdfium2 as pdfium

    if recibos is None:
        recibos = leer(pdf)
    with reconciliation_transaction():
        preparados = empleados_y_existentes(recibos)
        nuevos = 0
        with pdfium.PdfDocument(pdf) as origen:
            for r in preparados:
                nombre = remuneraciones.nombre_archivo_recibo(r["fecha"], r["empleado"])
                carpeta = Path(remuneraciones.CARPETA_RECIBOS) / str(r["anio"])
                carpeta.mkdir(parents=True, exist_ok=True)
                destino = carpeta / nombre
                if destino.exists():
                    # Reintento con el mismo recibo: verifica contenido económico antes de reutilizar.
                    anterior = leer(destino.read_bytes())
                    if len(anterior) != 1 or any(anterior[0][k] != r[k] for k in ("cuil", "periodo", "neto", "valores")):
                        raise ValueError(f"Ya existe otro archivo para {r['empleado']}; revisar antes de reemplazar")
                else:
                    with pdfium.PdfDocument.new() as individual:
                        individual.import_pages(origen, [r["pagina"]])
                        individual.save(destino)
                relativo = f"Personal\\Recibos\\{r['anio']}\\{nombre}"
                if r["existente"]:
                    continue
                columnas = list(r["valores"])
                id_salario = execute_insert_returning_id(
                    "INSERT INTO dbo.Remuneraciones (IdContacto, [Fecha de pago], [Periodo liquidado], Recibo, "
                    + ", ".join(f"[{c}]" for c in columnas) + ") OUTPUT INSERTED.IdSalario VALUES ("
                    + ", ".join("?" for _ in range(len(columnas)+4)) + ")",
                    (r["contacto"], r["fecha"], r["periodo"], relativo, *r["valores"].values()))
                r["existente"] = id_salario
                nuevos += 1
    return {"estado": "cargado_solo" if nuevos else "ya_estaba", "total": sum(r["neto"] for r in preparados),
            "fecha": preparados[0]["fecha"], "numero": preparados[0]["periodo"], "recibos": preparados}


def procesar(mail, adj, texto: str, sha: str, id_corrida: int | None) -> str:
    from src.features.documentos_nuevos import repository, rutina

    resumen = "Resumen de Sueldos" in texto
    if resumen:
        periodo = re.search(r"Per.odo: Mensual (\d{2})/(\d{4})", texto)
        if not periodo:
            raise ValueError("No se reconoce el período del resumen de sueldos")
        mes, anio = int(periodo[1]), int(periodo[2])
        fecha = datetime(anio, mes, monthrange(anio, mes)[1])
        # El resumen usa coma de miles y punto decimal; el recibo usa formato argentino.
        filas = re.findall(r"^\d{8} .+ (\d[\d,]*\.\d{2})$", texto, re.M)
        total = re.search(r"^Total General:.* (\d[\d,]*\.\d{2})$", texto, re.M)
        if not filas or not total or sum(Decimal(v.replace(",", "")) for v in filas) != Decimal(total[1].replace(",", "")):
            raise ValueError("Los netos del resumen de sueldos no cierran al centavo")
        datos = {"fecha": fecha, "numero": f"{MESES[mes-1]} {anio}", "total": Decimal(total[1].replace(",", "")),
                 "estado": "ya_estaba"}
    else:
        recibos = leer(adj.contenido)
        datos = {"fecha": recibos[0]["fecha"]}
    carpeta = Path(remuneraciones.CARPETA_RECIBOS) / str(datos["fecha"].year)
    nombre = f"{datos['fecha']:%Y %m} {'Resumen sueldos' if resumen else 'Recibos completos'}.pdf"
    ruta = rutina._guardar(carpeta, nombre, adj.contenido, sha)
    with reconciliation_transaction():
        if not resumen:
            datos = cargar(adj.contenido, ruta)
        repository.registrar_documento({
            "idRutinaCorrida": id_corrida, "origen": "mail", "mailEntryId": mail.entry_id,
            "mailRemitente": mail.remitente, "mailAsunto": mail.asunto, "mailRecibido": mail.recibido,
            "sha256": sha, "ruta": ruta, "tipo": "resumen_sueldos" if resumen else "recibos_sueldo",
            "modulo": "tesoreria", "fecha": datos["fecha"], "numero": datos["numero"], "total": datos["total"],
            "estado": datos["estado"],
        })
    return datos["estado"]
