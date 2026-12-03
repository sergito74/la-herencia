"""Carga reproducible del catálogo sanitario (`GanProductoSanitario`) y de la plantilla
versionada 2027 de La Herencia (TB06).

Principios garantizados:
- Simulación (`simular_carga_plan_2027`) 100 % solo lectura: informa qué se crearía, qué
  se reutilizaría, qué tiene conflictos y qué queda pendiente («A confirmar» / «Por ubicar»).
- Separación estricta de `dbo.vw_ProductosBase` (insumos agrícolas, `IdProducto >= 10004`):
  los productos sanitarios propios usan un rango dedicado disjunto (`1001..1016`) y clave
  natural única (`ClaveSanitaria`) en `dbo.GanProductoSanitarioCatalogo`.
- Vínculo con `dbo.Rubros` (`Vacunas` `2047893466`, `Productos Veterinarios` `2047893453`,
  `Inseminacion` `639489777`) mediante `dbo.GanProductoSanitarioRubro` (N:M sin duplicados,
  N:1 para el rubro principal).
- Reutiliza `plantilla.crear_version` de TB06 (deja la plantilla en `borrador`, nunca la
  publica automáticamente ni genera tareas reales).
- Atomicidad e idempotencia: toda la aplicación corre en una única transacción bajo
  `ganaderia_transaction("agenda")`; un error revierte todo (cero carga parcial), repetir
  no duplica productos, vínculos ni versiones, y se preservan los ajustes manuales.
"""

from __future__ import annotations

from typing import Callable

from src.features.ganaderia import plantilla

# Identificadores verificados en WC.dbo.Rubros (PK Rubros$PrimaryKey)
RUBRO_VACUNAS = 2047893466
RUBRO_PROD_VETERINARIOS = 2047893453
RUBRO_INSEMINACION = 639489777

RUBROS_APROBADOS = {
    RUBRO_VACUNAS: "Vacunas",
    RUBRO_PROD_VETERINARIOS: "Productos Veterinarios",
    RUBRO_INSEMINACION: "Inseminacion",
}

ESTABLECIMIENTO_LA_HERENCIA = 1
NOMBRE_PLANTILLA_2027 = "Plan Sanitario 2027 · La Herencia"


def catalogo_sanitario_2027() -> list[dict]:
    """Definición reproducible de los 16 productos/insumos sanitarios 2027 (Decisiones #1–#13).

    Rango de `IdProducto`: `1001..1016` (estrictamente disjunto de `vw_ProductosBase`,
    cuyo mínimo verificado en `WC` es `10004`).
    """
    return [
        {
            "idProducto": 1001,
            "claveSanitaria": "aftosa_bioaftogen",
            "nombre": "Aftosa (Bioaftogen / oficial)",
            "marcaReferencia": "Bioaftogen (Biogénesis Bagó)",
            "tipo": "vacuna",
            "dosisPorCabeza": 1.0,
            "unidadDosis": "dosis",
            "carenciaDias": 0,
            "fuenteCarencia": "Prospecto Biogénesis Bagó Bioaftogen (sujeto a restricción SENASA traslados)",
            "fuenteVerificable": "Prospecto Bioaftogen + SENASA Res. 711/2025, 201/2026, Disp. 21/2026 y 27/2026 + Det_Compras Agrovet 2024-2026",
            "estadoDefinicion": "aprobado",
            "notaClinica": "2 ml IM profunda. 1ª camp todo el rodeo; 2ª camp solo Terneros/as SIGSA (corte al pie 1-4m a confirmar con vacunador).",
            "rubros": [{"idRubro": RUBRO_VACUNAS, "esPrincipal": True, "nota": "Rubro principal Vacunas (Det_Compras Agrovet/Hojobar)"}],
            "pendienteMotivo": None,
        },
        {
            "idProducto": 1002,
            "claveSanitaria": "carbunclo_biocarbogen2",
            "nombre": "Carbunclo (Bio-Carbogen 2)",
            "marcaReferencia": "Bio-Carbogen 2 (Biogénesis Bagó)",
            "tipo": "vacuna",
            "dosisPorCabeza": 1.0,
            "unidadDosis": "dosis",
            "carenciaDias": None,
            "fuenteCarencia": None,
            "fuenteVerificable": "Prospecto Bio-Carbogen 2 + MDA PBA (>8m obligatorio) + Det_Compras Agrovet 2025-2026",
            "estadoDefinicion": "aprobado",
            "notaClinica": "2 ml SC anual >8 meses. No aplicar con antibióticos simultáneos (esporos vivos Sterne). Confirmar carencia en marbete del frasco.",
            "rubros": [{"idRubro": RUBRO_VACUNAS, "esPrincipal": True, "nota": "Rubro principal Vacunas"}],
            "pendienteMotivo": "Confirmar carencia en marbete del frasco al dar de alta stock (biológico vivo Sterne).",
        },
        {
            "idProducto": 1003,
            "claveSanitaria": "brucelosis_cepa19",
            "nombre": "Brucelosis Cepa 19",
            "marcaReferencia": "Vacuna Brucelosis Cepa 19 (SENASA)",
            "tipo": "vacuna",
            "dosisPorCabeza": 1.0,
            "unidadDosis": "dosis",
            "carenciaDias": 0,
            "fuenteCarencia": "SENASA Programa Brucelosis (hembras 3-8 meses, única dosis de por vida)",
            "fuenteVerificable": "SENASA Programa Brucelosis + Res. 936/2025 + Det_Compras Agrovet 2024-2026",
            "estadoDefinicion": "aprobado",
            "notaClinica": "2 ml SC exclusiva terneras 3-8m (pasada única marzo: camada 5-8m). Cadena de frío 2-8 °C.",
            "rubros": [{"idRubro": RUBRO_VACUNAS, "esPrincipal": True, "nota": "Rubro principal Vacunas"}],
            "pendienteMotivo": None,
        },
        {
            "idProducto": 1004,
            "claveSanitaria": "diarrea_neonatal_rotatecj5",
            "nombre": "Diarrea neonatal (Rotatec J5)",
            "marcaReferencia": "Rotatec J5 (Biogénesis Bagó)",
            "tipo": "vacuna",
            "dosisPorCabeza": 1.0,
            "unidadDosis": "dosis",
            "carenciaDias": 0,
            "fuenteCarencia": "Prospecto Biogénesis Bagó Rotatec J5 (0 días carne y leche)",
            "fuenteVerificable": "Prospecto Rotatec J5 + INTA cría Bs. As. + Det_Compras Agrovet jun-2026",
            "estadoDefinicion": "aprobado",
            "notaClinica": "3 ml SC/IM. Vaquillonas preñadas 2 dosis (mayo y junio: 60 y 30d preparto); vacas preñadas 1 dosis (junio).",
            "rubros": [{"idRubro": RUBRO_VACUNAS, "esPrincipal": True, "nota": "Rubro principal Vacunas"}],
            "pendienteMotivo": None,
        },
        {
            "idProducto": 1005,
            "claveSanitaria": "respiratorias_biopoligen_hs",
            "nombre": "Respiratorias / Neumonía (Biopoligen HS)",
            "marcaReferencia": "Biopoligen HS (Biogénesis Bagó)",
            "tipo": "vacuna",
            "dosisPorCabeza": 1.0,
            "unidadDosis": "dosis",
            "carenciaDias": 0,
            "fuenteCarencia": "Prospecto Biogénesis Bagó Biopoligen HS (0 días)",
            "fuenteVerificable": "Prospecto Biopoligen HS + INTA cría + Det_Compras Agrovet oct-2026 / dic-2025",
            "estadoDefinicion": "aprobado",
            "notaClinica": "5 ml SC. Al pie 2 dosis (nov + dic, sep. 21-30d); refuerzo 1 dosis al destete (abr).",
            "rubros": [{"idRubro": RUBRO_VACUNAS, "esPrincipal": True, "nota": "Rubro principal Vacunas"}],
            "pendienteMotivo": None,
        },
        {
            "idProducto": 1006,
            "claveSanitaria": "clostridiales_bioclostrigen_j5",
            "nombre": "Clostridiales (Bioclostrigen J5)",
            "marcaReferencia": "Bioclostrigen J5 (Biogénesis Bagó)",
            "tipo": "vacuna",
            "dosisPorCabeza": 1.0,
            "unidadDosis": "dosis",
            "carenciaDias": 0,
            "fuenteCarencia": "Prospecto Biogénesis Bagó Bioclostrigen J5 (0 días)",
            "fuenteVerificable": "Prospecto Bioclostrigen J5 + INTA cría + Det_Compras Agrovet 2024-2026",
            "estadoDefinicion": "aprobado",
            "notaClinica": "2 ml SC. Al pie >=2-3m: 2 dosis (nov + dic, sep. 21-30d); refuerzo 1 dosis al destete (abr).",
            "rubros": [{"idRubro": RUBRO_VACUNAS, "esPrincipal": True, "nota": "Rubro principal Vacunas"}],
            "pendienteMotivo": None,
        },
        {
            "idProducto": 1007,
            "claveSanitaria": "reproductivas_bioabortogen_h",
            "nombre": "Reproductivas (Bioabortogen H)",
            "marcaReferencia": "Bioabortogen H (Biogénesis Bagó)",
            "tipo": "vacuna",
            "dosisPorCabeza": 1.0,
            "unidadDosis": "dosis",
            "carenciaDias": 0,
            "fuenteCarencia": "Prospecto Biogénesis Bagó Bioabortogen H (0 días)",
            "fuenteVerificable": "Prospecto Bioabortogen H + INTA cría + Det_Compras Agrovet 2024-2026",
            "estadoDefinicion": "aprobado",
            "notaClinica": "5 ml SC, 30-60d pre-servicio 1/10 (ago-sep). 2 dosis vaquillonas 1er servicio; 1 dosis refuerzo vacas y toros.",
            "rubros": [{"idRubro": RUBRO_VACUNAS, "esPrincipal": True, "nota": "Rubro principal Vacunas"}],
            "pendienteMotivo": None,
        },
        {
            "idProducto": 1008,
            "claveSanitaria": "cobre_cobrexilin_plus",
            "nombre": "Cobre inyectable (Cobrexilin Plus)",
            "marcaReferencia": "Cobrexilin Plus (Brouwer)",
            "tipo": "otro",
            "dosisPorCabeza": 5.0,
            "unidadDosis": "ml",
            "carenciaDias": 0,
            "fuenteCarencia": "Prospecto Brouwer Cobrexilin Plus (0 días carne y leche)",
            "fuenteVerificable": "Prospecto Brouwer Cobrexilin Plus + Det_Compras Agrovet oct-2026 y nov-2025",
            "estadoDefinicion": "aprobado",
            "notaClinica": "SC por peso: 4 ml vaquillonas (201-400 kg), 5 ml vacas (350-450 kg). Intervalo mín. 30d; evitar sobredosis Cu/Se.",
            "rubros": [{"idRubro": RUBRO_PROD_VETERINARIOS, "esPrincipal": True, "nota": "Rubro principal Productos Veterinarios"}],
            "pendienteMotivo": None,
        },
        {
            "idProducto": 1009,
            "claveSanitaria": "sales_minerales_invierno",
            "nombre": "Sales Minerales invernales (A confirmar)",
            "marcaReferencia": None,
            "tipo": "otro",
            "dosisPorCabeza": 1.8,
            "unidadDosis": "kg",
            "carenciaDias": None,
            "fuenteCarencia": None,
            "fuenteVerificable": "Excel 2026 (60 g/día = 1,8 kg/cab/mes) · Sin compras en Det_Compras 2023-2026",
            "estadoDefinicion": "a_confirmar",
            "notaClinica": "A confirmar marca, formulación magnesiada anti-hipomagnesemia, carencia y rubro de Compras. 60 g/cab/día = 1,8 kg/mes.",
            "rubros": [],
            "pendienteMotivo": "A confirmar: sin marca identificada, sin compras 2023-2026 y rubro de Compras a definir.",
        },
        {
            "idProducto": 1010,
            "claveSanitaria": "ivermectina_1pct_bagomectina",
            "nombre": "Ivermectina 1% (Bagomectina)",
            "marcaReferencia": "Bagomectina 1% (Biogénesis Bagó)",
            "tipo": "antiparasitario",
            "dosisPorCabeza": 4.0,
            "unidadDosis": "ml",
            "carenciaDias": 35,
            "fuenteCarencia": "Prospecto Biogénesis Bagó Bagomectina 1% (35 días carne)",
            "fuenteVerificable": "Prospecto Bagomectina 1% + Det_Compras Agrovet oct-2026 + criterio HPG Veterinario",
            "estadoDefinicion": "aprobado",
            "notaClinica": "1 ml/50 kg SC por peso real (ref. 4 ml = 200 kg) + HPG previo. Descartada L.A. 3,15% (122d carencia).",
            "rubros": [{"idRubro": RUBRO_PROD_VETERINARIOS, "esPrincipal": True, "nota": "Rubro principal Productos Veterinarios (oct-2026 imputada históricamente en Vacunas)"}],
            "pendienteMotivo": None,
        },
        {
            "idProducto": 1011,
            "claveSanitaria": "ricobendazol_recr_primavera",
            "nombre": "Ricobendazol inyectable (por peso)",
            "marcaReferencia": "Ricoverm 15% / Paraxane (confirmar concentración en frasco)",
            "tipo": "antiparasitario",
            "dosisPorCabeza": 7.5,
            "unidadDosis": "ml",
            "carenciaDias": None,
            "fuenteCarencia": None,
            "fuenteVerificable": "Prospectos Ricobendazol 15%/10% + Det_Compras Campo y Tec jul-2024 + Vet",
            "estadoDefinicion": "aprobado",
            "notaClinica": "Dosificar por peso real (recría 12-15m ~280-300 kg: ref. 7,5 ml al 15%) + HPG. Confirmar carencia en marbete (14-28d al 15% vs 49d al 10%).",
            "rubros": [{"idRubro": RUBRO_PROD_VETERINARIOS, "esPrincipal": True, "nota": "Rubro principal Productos Veterinarios"}],
            "pendienteMotivo": "Confirmar concentración y carencia en marbete del frasco al cargar stock.",
        },
        {
            "idProducto": 1012,
            "claveSanitaria": "doramectina_dectomax",
            "nombre": "Dectomax (Doramectina 1%)",
            "marcaReferencia": "Dectomax 1% (Zoetis)",
            "tipo": "antiparasitario",
            "dosisPorCabeza": 2.0,
            "unidadDosis": "ml",
            "carenciaDias": 50,
            "fuenteCarencia": "Registro SENASA Dectomax 1% Zoetis (50 días carne; confirmar marbete del frasco)",
            "fuenteVerificable": "Prospecto Zoetis Dectomax 1% + Det_Compras Agrovet oct-2025 / Campo y Tec sep-2024",
            "estadoDefinicion": "aprobado",
            "notaClinica": "1 ml/50 kg SC/IM en castración (terneros al pie 70-130 kg -> 1,5-2,5 ml; ref. 2 ml).",
            "rubros": [{"idRubro": RUBRO_PROD_VETERINARIOS, "esPrincipal": True, "nota": "Rubro principal Productos Veterinarios"}],
            "pendienteMotivo": None,
        },
        {
            "idProducto": 1013,
            "claveSanitaria": "pomada_cacique_pasta",
            "nombre": "Pomada antiparasitaria (Cacique Pasta)",
            "marcaReferencia": "Cacique Pasta (MSD Salud Animal)",
            "tipo": "antiparasitario",
            "dosisPorCabeza": 10.0,
            "unidadDosis": "g",
            "carenciaDias": 3,
            "fuenteCarencia": "Prospecto MSD Salud Animal Cacique Pasta (3 días carne y leche)",
            "fuenteVerificable": "Prospecto MSD Cacique Pasta + Det_Compras Agrovet oct-2026",
            "estadoDefinicion": "aprobado",
            "notaClinica": "Uso tópico en herida de castración (~10 g/cab). Control visual de miasis a los 3-5 días.",
            "rubros": [{"idRubro": RUBRO_PROD_VETERINARIOS, "esPrincipal": True, "nota": "Rubro principal Productos Veterinarios"}],
            "pendienteMotivo": None,
        },
        {
            "idProducto": 1014,
            "claveSanitaria": "kit_iatf_pack_dispocel",
            "nombre": "Kit inseminación (Pack Dispocel Monouso 0,6 g)",
            "marcaReferencia": "Pack Repr Dispocel Monouso 0,6 g",
            "tipo": "otro",
            "dosisPorCabeza": 1.0,
            "unidadDosis": "unidad",
            "carenciaDias": None,
            "fuenteCarencia": None,
            "fuenteVerificable": "Det_Compras Agrovet nov-2026 y oct-2025 + alerta trazabilidad hormonal Veterinario",
            "estadoDefinicion": "a_confirmar",
            "notaClinica": "1 kit/hembra IATF octubre (configurable). Dispositivo P4 = 0d; carencia de inyectables (estradiol/PGF2a/eCG) A confirmar.",
            "rubros": [{"idRubro": RUBRO_INSEMINACION, "esPrincipal": True, "nota": "Rubro principal Inseminacion"}],
            "pendienteMotivo": "A confirmar: carencia de inyectables hormonales del pack Dispocel ante eventual descarte a faena.",
        },
        {
            "idProducto": 1015,
            "claveSanitaria": "semen_iatf_pajuela",
            "nombre": "Semen inseminación (pajuelas)",
            "marcaReferencia": "Semen Rumi / proveedor genética",
            "tipo": "otro",
            "dosisPorCabeza": 1.0,
            "unidadDosis": "dosis",
            "carenciaDias": 0,
            "fuenteCarencia": "Material genético (no aplica período de retiro)",
            "fuenteVerificable": "Det_Compras Juan Debernardi 2024-2026 + Decisión #5 Sergio",
            "estadoDefinicion": "aprobado",
            "notaClinica": "1 dosis/hembra IATF octubre (+5-10% margen operativo en compras).",
            "rubros": [{"idRubro": RUBRO_INSEMINACION, "esPrincipal": True, "nota": "Rubro principal Inseminacion"}],
            "pendienteMotivo": None,
        },
        {
            "idProducto": 1016,
            "claveSanitaria": "vainas_iatf",
            "nombre": "Vainas inseminación",
            "marcaReferencia": "Vainas Verde SBS / Minitube",
            "tipo": "otro",
            "dosisPorCabeza": 1.0,
            "unidadDosis": "unidad",
            "carenciaDias": 0,
            "fuenteCarencia": "Material descartable (no aplica período de retiro)",
            "fuenteVerificable": "Det_Compras Agrovet oct-2025 / Campo y Tec sep-2024 + Decisión #5 Sergio",
            "estadoDefinicion": "aprobado",
            "notaClinica": "1 unidad/hembra IATF octubre (+5-10% margen). Verificar calibre compatible (0,25 vs 0,5 ml).",
            "rubros": [{"idRubro": RUBRO_INSEMINACION, "esPrincipal": True, "nota": "Rubro principal Inseminacion"}],
            "pendienteMotivo": None,
        },
    ]


def items_plantilla_2027(*, incluir_iatf_vacas: bool = False) -> list[dict]:
    """Ítems de la plantilla versionada 2027 de La Herencia (13 decisiones aprobadas + Veterinario)."""
    items = [
        # --- MARZO (Decisión #11: Brucelosis Cepa 19 pasada única) ---
        {
            "claveActividad": "brucelosis_cepa19_terneras",
            "actividad": "Brucelosis Cepa 19",
            "titulo": "Brucelosis Cepa 19 · Terneras 3-8 meses (pasada única marzo)",
            "tipoRecorrido": "campania",
            "idCategoria": 1,  # Terneras
            "mesDesde": 3,
            "mesHasta": 3,
            "diaTentativo": None,
            "certezaInicial": "tentativo",
            "responsable": "FUNDEBO / Vacunador privado acreditado",
            "dosisClinica": "2 ml SC (1 dosis única de por vida · Cepa 19)",
            "fechaClinicaEstado": "Por ubicar (pasada única marzo)",
            "fuentePlan": "SENASA Programa Brucelosis + Res. 936/2025 + Decisiones #2 y #11 Sergio",
            "estadoConsenso": "pendiente_oficial",
            "nota": "Elegibilidad: hembras 3-8m (5-8m en marzo), única de por vida (excluye >8m y adultas) | Vacunador: FUNDEBO / Vacunador privado acreditado",
        },
        # --- ABRIL ---
        {
            "claveActividad": "aftosa_1a_general",
            "actividad": "Aftosa 1ª campaña",
            "titulo": "Aftosa 1ª campaña (rodeo general)",
            "tipoRecorrido": "campania",
            "idCategoria": None,
            "mesDesde": 4,
            "mesHasta": 4,
            "diaTentativo": None,
            "certezaInicial": "tentativo",
            "responsable": "FUNDEBO / Vacunador privado acreditado",
            "dosisClinica": "2 ml IM profunda (1 dosis · Bioaftogen / oficial)",
            "fechaClinicaEstado": "Por ubicar (sin calendario 2027)",
            "fuentePlan": "SENASA Res. 711/2025 + Res. 201/2026 + Disp. 27/2026 + Acta FUNDEBO 2026",
            "estadoConsenso": "pendiente_oficial",
            "nota": "Elegibilidad: 100% rodeo bovino (Id=1..14) | Vacunador seleccionable: FUNDEBO / Vacunador privado acreditado",
        },
        {
            "claveActividad": "destete_terneros_m",
            "actividad": "Destete e identificación",
            "titulo": "Destete + ID electrónica + SIGSA · Terneros",
            "tipoRecorrido": "destete",
            "idCategoria": 2,  # Terneros
            "mesDesde": 4,
            "mesHasta": 4,
            "diaTentativo": 15,
            "certezaInicial": "tentativo",
            "responsable": "Antonio Marcelo Sierra",
            "dosisClinica": "Refuerzo 1d Biopoligen HS + 1d Bioclostrigen J5",
            "fechaClinicaEstado": "A confirmar",
            "fuentePlan": "Decisiones Sergio + SENASA ID electrónica + Vet",
            "estadoConsenso": "confirmado",
            "nota": "Elegibilidad: machos destete 6-9m (antes del 1er movimiento) | Constancia SIGSA",
        },
        {
            "claveActividad": "destete_terneras_h",
            "actividad": "Destete e identificación",
            "titulo": "Destete + ID electrónica + SIGSA · Terneras",
            "tipoRecorrido": "destete",
            "idCategoria": 1,  # Terneras
            "mesDesde": 4,
            "mesHasta": 4,
            "diaTentativo": 15,
            "certezaInicial": "tentativo",
            "responsable": "Antonio Marcelo Sierra",
            "dosisClinica": "Refuerzo 1d Biopoligen HS + 1d Bioclostrigen J5",
            "fechaClinicaEstado": "A confirmar",
            "fuentePlan": "Decisiones Sergio + SENASA ID electrónica + Vet",
            "estadoConsenso": "confirmado",
            "nota": "Elegibilidad: hembras destete 6-9m (antes del 1er movimiento) | Constancia SIGSA",
        },
        {
            "claveActividad": "tacto_vacas",
            "actividad": "Tacto",
            "titulo": "Tacto diagnóstico · Vacas",
            "tipoRecorrido": "trabajo",
            "subtipoTrabajo": "Tacto",
            "idCategoria": 11,  # Vacas
            "mesDesde": 4,
            "mesHasta": 4,
            "diaTentativo": 20,
            "certezaInicial": "tentativo",
            "responsable": "Antonio Marcelo Sierra",
            "dosisClinica": "No aplica (trabajo veterinario)",
            "fechaClinicaEstado": "A confirmar",
            "fuentePlan": "Decisión Sergio (abr-may) + Excel 2026",
            "estadoConsenso": "confirmado",
            "nota": "Elegibilidad: vacas en servicio (ventana abr-may) | Preñadas pasan a Id=12",
        },
        {
            "claveActividad": "tacto_vaquillonas",
            "actividad": "Tacto",
            "titulo": "Tacto diagnóstico · Vaquillonas servicio",
            "tipoRecorrido": "trabajo",
            "subtipoTrabajo": "Tacto",
            "idCategoria": 6,  # Vaquillonas 2 dientes
            "mesDesde": 4,
            "mesHasta": 4,
            "diaTentativo": 20,
            "certezaInicial": "tentativo",
            "responsable": "Antonio Marcelo Sierra",
            "dosisClinica": "No aplica (trabajo veterinario)",
            "fechaClinicaEstado": "A confirmar",
            "fuentePlan": "Decisión #10 Sergio + Excel 2026 + Vet",
            "estadoConsenso": "confirmado",
            "nota": "Elegibilidad: destino servicio (excluye Vaq 1-2 venta Id=5) | Preñadas pasan a Id=7",
        },
        {
            "claveActividad": "sangrado_vacas_mant",
            "actividad": "Sangrado de mantenimiento",
            "titulo": "Sangrado mantenimiento estatus libre · Vacas",
            "tipoRecorrido": "trabajo",
            "subtipoTrabajo": "Sangrado",
            "idCategoria": 11,  # Vacas
            "mesDesde": 4,
            "mesHasta": 4,
            "diaTentativo": 20,
            "certezaInicial": "tentativo",
            "responsable": "Antonio Marcelo Sierra",
            "dosisClinica": "No aplica (muestreo TB07)",
            "fechaClinicaEstado": "A confirmar",
            "fuentePlan": "SENASA estatus libre + Excel 2026",
            "estadoConsenso": "confirmado",
            "nota": "Elegibilidad: vacas adultas | Trazabilidad tubo-caravana TB07",
        },
        {
            "claveActividad": "cobre_vacas",
            "actividad": "Suplementación Cobre",
            "titulo": "Cobre inyectable · Vacas",
            "tipoRecorrido": "aplicacion",
            "idCategoria": 11,  # Vacas
            "mesDesde": 4,
            "mesHasta": 4,
            "diaTentativo": 20,
            "certezaInicial": "tentativo",
            "responsable": "Antonio Marcelo Sierra",
            "dosisClinica": "5 ml SC (Cobrexilin Plus · carencia 0 días)",
            "fechaClinicaEstado": "A confirmar",
            "fuentePlan": "Decisión #12 Sergio + Prospecto Brouwer + Det_Compras 2025-2026",
            "estadoConsenso": "confirmado",
            "nota": "Elegibilidad: vacas adultas (350-450 kg) | Intervalo mín. 30d",
        },
        {
            "claveActividad": "cobre_vaq_servicio",
            "actividad": "Suplementación Cobre",
            "titulo": "Cobre inyectable · Vaquillonas servicio",
            "tipoRecorrido": "aplicacion",
            "idCategoria": 7,  # Vaquillonas preñadas
            "mesDesde": 4,
            "mesHasta": 4,
            "diaTentativo": 20,
            "certezaInicial": "tentativo",
            "responsable": "Antonio Marcelo Sierra",
            "dosisClinica": "4 ml SC (Cobrexilin Plus · carencia 0 días)",
            "fechaClinicaEstado": "A confirmar",
            "fuentePlan": "Decisiones #10 y #12 Sergio + Prospecto Brouwer",
            "estadoConsenso": "confirmado",
            "nota": "Elegibilidad: vaquillonas destino servicio (excluye venta Id=5)",
        },
        # --- MAYO (Decisión #11: Diarrea neonatal 1ª dosis vaquillonas) ---
        {
            "claveActividad": "preparto_diarrea_vaq_d1",
            "actividad": "Preparto · Diarrea neonatal",
            "titulo": "Diarrea neonatal 1ª dosis (60d preparto) · Vaq. preñadas",
            "tipoRecorrido": "aplicacion",
            "idCategoria": 7,  # Vaquillonas preñadas
            "mesDesde": 5,
            "mesHasta": 5,
            "diaTentativo": 15,
            "certezaInicial": "tentativo",
            "responsable": "Antonio Marcelo Sierra",
            "dosisClinica": "3 ml SC/IM (1ª de 2d · Rotatec J5)",
            "fechaClinicaEstado": "A confirmar",
            "fuentePlan": "Decisiones #11 y #12 Sergio + Prospecto Rotatec J5 + INTA",
            "estadoConsenso": "confirmado",
            "nota": "Elegibilidad: hembras gestantes primíparas (excluye venta Id=5) | 60d preparto",
        },
        # --- JUNIO ---
        {
            "claveActividad": "preparto_diarrea_vaq_d2",
            "actividad": "Preparto · Diarrea neonatal",
            "titulo": "Diarrea neonatal 2ª dosis (30d preparto) · Vaq. preñadas",
            "tipoRecorrido": "aplicacion",
            "idCategoria": 7,  # Vaquillonas preñadas
            "mesDesde": 6,
            "mesHasta": 6,
            "diaTentativo": 15,
            "certezaInicial": "tentativo",
            "responsable": "Antonio Marcelo Sierra",
            "dosisClinica": "3 ml SC/IM (2ª dosis · Rotatec J5)",
            "fechaClinicaEstado": "A confirmar",
            "fuentePlan": "Decisiones #11 y #12 Sergio + Prospecto Rotatec J5 + INTA",
            "estadoConsenso": "confirmado",
            "nota": "Elegibilidad: hembras gestantes primíparas con 1ª dosis en mayo | 30d preparto",
        },
        {
            "claveActividad": "preparto_diarrea_vacas",
            "actividad": "Preparto · Diarrea neonatal",
            "titulo": "Diarrea neonatal refuerzo (30d preparto) · Vacas preñadas",
            "tipoRecorrido": "aplicacion",
            "idCategoria": 12,  # Vacas preñadas
            "mesDesde": 6,
            "mesHasta": 6,
            "diaTentativo": 15,
            "certezaInicial": "tentativo",
            "responsable": "Antonio Marcelo Sierra",
            "dosisClinica": "3 ml SC/IM (1d refuerzo · Rotatec J5)",
            "fechaClinicaEstado": "A confirmar",
            "fuentePlan": "Decisiones #11 y #12 Sergio + Prospecto Rotatec J5 + INTA",
            "estadoConsenso": "confirmado",
            "nota": "Elegibilidad: vacas gestantes ya inmunizadas (30d preparto)",
        },
        {
            "claveActividad": "rev_toros",
            "actividad": "Revisación de toros",
            "titulo": "Revisación clínica + raspaje + sangrado · Toros",
            "tipoRecorrido": "trabajo",
            "subtipoTrabajo": "RevisiónToros",
            "idCategoria": 14,  # Toros
            "mesDesde": 6,
            "mesHasta": 6,
            "diaTentativo": 15,
            "certezaInicial": "tentativo",
            "responsable": "Antonio Marcelo Sierra",
            "dosisClinica": "No aplica (trabajo veterinario)",
            "fechaClinicaEstado": "A confirmar",
            "fuentePlan": "Piloto P1 053 + Excel 2026 + INTA cría",
            "estadoConsenso": "confirmado",
            "nota": "Elegibilidad: machos reproductores adultos | Incluye raspaje Campylobacter/Tritrichomonas",
        },
        {
            "claveActividad": "rev_toritos",
            "actividad": "Revisación de toros",
            "titulo": "Revisación clínica + laboratorio · Toritos",
            "tipoRecorrido": "trabajo",
            "subtipoTrabajo": "RevisiónToros",
            "idCategoria": 9,  # Toritos
            "mesDesde": 6,
            "mesHasta": 6,
            "diaTentativo": 15,
            "certezaInicial": "tentativo",
            "responsable": "Antonio Marcelo Sierra",
            "dosisClinica": "No aplica (trabajo veterinario)",
            "fechaClinicaEstado": "A confirmar",
            "fuentePlan": "Excel 2026 + INTA cría",
            "estadoConsenso": "confirmado",
            "nota": "Elegibilidad: machos jóvenes destino reproducción",
        },
        {
            "claveActividad": "antiparasit_inv_terneros",
            "actividad": "Antiparasitario invernal",
            "titulo": "Antiparasitario invernal recría · Terneros",
            "tipoRecorrido": "aplicacion",
            "idCategoria": 2,  # Terneros
            "mesDesde": 6,
            "mesHasta": 6,
            "diaTentativo": 15,
            "certezaInicial": "tentativo",
            "responsable": "Antonio Marcelo Sierra",
            "dosisClinica": "1 ml/50 kg SC por peso (Bagomectina 1% · HPG previo)",
            "fechaClinicaEstado": "A confirmar",
            "fuentePlan": "Decisión #12 Sergio + Prospecto Bagomectina 1% + Vet",
            "estadoConsenso": "confirmado",
            "nota": "Elegibilidad: machos recría 8-11m (destetados abr) | Carencia 35d (descartada L.A. 3,15%)",
        },
        {
            "claveActividad": "antiparasit_inv_terneras",
            "actividad": "Antiparasitario invernal",
            "titulo": "Antiparasitario invernal recría · Terneras",
            "tipoRecorrido": "aplicacion",
            "idCategoria": 1,  # Terneras
            "mesDesde": 6,
            "mesHasta": 6,
            "diaTentativo": 15,
            "certezaInicial": "tentativo",
            "responsable": "Antonio Marcelo Sierra",
            "dosisClinica": "1 ml/50 kg SC por peso (Bagomectina 1% · HPG previo)",
            "fechaClinicaEstado": "A confirmar",
            "fuentePlan": "Decisión #12 Sergio + Prospecto Bagomectina 1% + Vet",
            "estadoConsenso": "confirmado",
            "nota": "Elegibilidad: hembras recría 8-11m (destetadas abr) | Carencia 35d (descartada L.A. 3,15%)",
        },
        # --- JUNIO, JULIO, AGOSTO (Sales Minerales: A confirmar) ---
        {
            "claveActividad": "sales_inv_vacas",
            "actividad": "Sales minerales invernales",
            "titulo": "Sales minerales invernales · Vacas preñadas",
            "tipoRecorrido": "aplicacion",
            "idCategoria": 12,  # Vacas preñadas
            "mesDesde": 6,
            "mesHasta": 8,
            "diaTentativo": 1,
            "certezaInicial": "tentativo",
            "responsable": "Antonio Marcelo Sierra",
            "dosisClinica": "A confirmar (60 g/cab/día = 1,8 kg/mes · magnesiada)",
            "fechaClinicaEstado": "A confirmar",
            "fuentePlan": "Excel 2026 + Decisión #12 Sergio (A confirmar marca/rubro)",
            "estadoConsenso": "pendiente_miguel",
            "nota": "Elegibilidad: vacas gestantes/parición jul-oct | Producto y rubro A confirmar",
        },
        {
            "claveActividad": "sales_inv_vaq",
            "actividad": "Sales minerales invernales",
            "titulo": "Sales minerales invernales · Vaquillonas preñadas",
            "tipoRecorrido": "aplicacion",
            "idCategoria": 7,  # Vaquillonas preñadas
            "mesDesde": 6,
            "mesHasta": 8,
            "diaTentativo": 1,
            "certezaInicial": "tentativo",
            "responsable": "Antonio Marcelo Sierra",
            "dosisClinica": "A confirmar (60 g/cab/día = 1,8 kg/mes · magnesiada)",
            "fechaClinicaEstado": "A confirmar",
            "fuentePlan": "Excel 2026 + Decisión #12 Sergio (A confirmar marca/rubro)",
            "estadoConsenso": "pendiente_miguel",
            "nota": "Elegibilidad: vaquillonas gestantes (excluye venta Id=5) | Producto y rubro A confirmar",
        },
        # --- AGOSTO Y SEPTIEMBRE (Decisiones #4 y #11: Reproductivas pre-servicio) ---
        {
            "claveActividad": "reprod_preserv_vaq",
            "actividad": "Reproductivas pre-servicio",
            "titulo": "Reproductivas pre-servicio (2 dosis) · Vaquillonas servicio",
            "tipoRecorrido": "aplicacion",
            "idCategoria": 6,  # Vaquillonas 2 dientes
            "mesDesde": 8,
            "mesHasta": 9,
            "diaTentativo": 15,
            "certezaInicial": "tentativo",
            "responsable": "Antonio Marcelo Sierra",
            "dosisClinica": "5 ml SC (Bioabortogen H · 2 dosis ago + sep)",
            "fechaClinicaEstado": "A confirmar",
            "fuentePlan": "Decisiones #4, #11 y #12 Sergio + INTA + Prospecto Bioabortogen H",
            "estadoConsenso": "confirmado",
            "nota": "Elegibilidad: vaquillonas 1er servicio 30-60d pre-servicio 1/10 (excluye venta Id=5)",
        },
        {
            "claveActividad": "reprod_preserv_vacas",
            "actividad": "Reproductivas pre-servicio",
            "titulo": "Reproductivas pre-servicio (refuerzo) · Vacas",
            "tipoRecorrido": "aplicacion",
            "idCategoria": 11,  # Vacas
            "mesDesde": 9,
            "mesHasta": 9,
            "diaTentativo": 1,
            "certezaInicial": "tentativo",
            "responsable": "Antonio Marcelo Sierra",
            "dosisClinica": "5 ml SC (Bioabortogen H · 1d refuerzo pre-servicio)",
            "fechaClinicaEstado": "A confirmar",
            "fuentePlan": "Decisiones #4, #11 y #12 Sergio + INTA + Prospecto Bioabortogen H",
            "estadoConsenso": "confirmado",
            "nota": "Elegibilidad: vacas en servicio (excluye Vacas conserva Id=13) | 30d pre-servicio 1/10",
        },
        {
            "claveActividad": "reprod_preserv_toros",
            "actividad": "Reproductivas pre-servicio",
            "titulo": "Reproductivas pre-servicio · Toros",
            "tipoRecorrido": "aplicacion",
            "idCategoria": 14,  # Toros
            "mesDesde": 9,
            "mesHasta": 9,
            "diaTentativo": 1,
            "certezaInicial": "tentativo",
            "responsable": "Antonio Marcelo Sierra",
            "dosisClinica": "5 ml SC (Bioabortogen H · refuerzo pre-servicio)",
            "fechaClinicaEstado": "A confirmar",
            "fuentePlan": "Decisiones #11 y #12 Sergio + INTA cría + Vet",
            "estadoConsenso": "confirmado",
            "nota": "Elegibilidad: toros en servicio | 30d pre-servicio 1/10",
        },
        # --- OCTUBRE (Decisión #5: IATF configurable año a año) ---
        {
            "claveActividad": "iatf_oct_vaq",
            "actividad": "Servicio / IATF",
            "titulo": "IATF octubre · Vaquillonas servicio",
            "tipoRecorrido": "trabajo",
            "subtipoTrabajo": "IATF",
            "idCategoria": 6,  # Vaquillonas 2 dientes
            "mesDesde": 10,
            "mesHasta": 10,
            "diaTentativo": 10,
            "certezaInicial": "tentativo",
            "responsable": "Antonio Marcelo Sierra",
            "dosisClinica": "1 Kit Dispocel + 1 Semen + 1 Vaina (carencia pack A confirmar)",
            "fechaClinicaEstado": "A confirmar",
            "fuentePlan": "Decisiones #5, #10 y #12 Sergio + Det_Compras",
            "estadoConsenso": "confirmado",
            "nota": "Elegibilidad: vaquillonas destino servicio (excluye venta Id=5) | IATF configurable año a año",
        },
        # --- NOVIEMBRE ---
        {
            "claveActividad": "aftosa_2a_terneros_as",
            "actividad": "Aftosa 2ª campaña",
            "titulo": "Aftosa 2ª campaña (solo Terneros/Terneras SIGSA)",
            "tipoRecorrido": "campania",
            "idCategoria": None,
            "mesDesde": 11,
            "mesHasta": 11,
            "diaTentativo": None,
            "certezaInicial": "tentativo",
            "responsable": "FUNDEBO / Vacunador privado acreditado",
            "dosisClinica": "2 ml IM profunda (1 dosis · Bioaftogen / oficial)",
            "fechaClinicaEstado": "Por ubicar (sin calendario 2027)",
            "fuentePlan": "Decisiones #1 y #9 Sergio + SENASA Res. 711/2025 + Disp. 21/2026 y 27/2026",
            "estadoConsenso": "pendiente_oficial",
            "nota": "Elegibilidad: solo Terneros/as SIGSA (excluye Vaq/Nov/Toritos y recategorizados Id=3/4; al pie 1-4m según SIGSA/vacunador) | Vacunador: FUNDEBO / Vacunador privado acreditado",
        },
        {
            "claveActividad": "carbunclo_anual_gt8m",
            "actividad": "Carbunclo anual",
            "titulo": "Carbunclo anual obligatorio (> 8 meses)",
            "tipoRecorrido": "campania",
            "idCategoria": None,
            "mesDesde": 11,
            "mesHasta": 11,
            "diaTentativo": None,
            "certezaInicial": "tentativo",
            "responsable": "FUNDEBO / Vacunador privado acreditado",
            "dosisClinica": "2 ml SC (1 dosis · Bio-Carbogen 2 · carencia marbete A confirmar)",
            "fechaClinicaEstado": "Por ubicar (acta digital MDA PBA)",
            "fuentePlan": "Decisiones #3 y #12 Sergio + MDA PBA (>8m)",
            "estadoConsenso": "pendiente_oficial",
            "nota": "Elegibilidad: todos los bovinos >8m (Id=3..14; excluye al pie <8m) | Sin antibióticos simultáneos | Vacunador: FUNDEBO / Vacunador privado acreditado",
        },
        {
            "claveActividad": "castracion_terneros_alpie",
            "actividad": "Castración",
            "titulo": "Castración + curabichera · Terneros al pie",
            "tipoRecorrido": "aplicacion",
            "idCategoria": 2,  # Terneros
            "mesDesde": 11,
            "mesHasta": 11,
            "diaTentativo": 5,
            "certezaInicial": "tentativo",
            "responsable": "Antonio Marcelo Sierra",
            "dosisClinica": "Dectomax 1 ml/50 kg (1,5-2,5 ml) + Cacique Pasta 10 g",
            "fechaClinicaEstado": "A confirmar",
            "fuentePlan": "Decisión #12 Sergio + Prospecto Dectomax/Cacique + Vet",
            "estadoConsenso": "confirmado",
            "nota": "Elegibilidad: machos al pie 1-4m (cohorte jul-oct) | Carencia Dectomax 50d / Cacique 3d",
        },
        {
            "claveActividad": "antiparasit_prim_novillitos",
            "actividad": "Antiparasitario primavera",
            "titulo": "Antiparasitario primavera recría · Novillitos",
            "tipoRecorrido": "aplicacion",
            "idCategoria": 4,  # Novillitos
            "mesDesde": 11,
            "mesHasta": 11,
            "diaTentativo": 15,
            "certezaInicial": "tentativo",
            "responsable": "Antonio Marcelo Sierra",
            "dosisClinica": "Ricobendazol por peso (~300 kg · carencia marbete A confirmar)",
            "fechaClinicaEstado": "A confirmar",
            "fuentePlan": "Decisiones #9 y #12 Sergio + Vet",
            "estadoConsenso": "confirmado",
            "nota": "Elegibilidad: machos recría 12-15m recategorizados (excluye al pie Id=2) | HPG + Ostertagia",
        },
        {
            "claveActividad": "antiparasit_prim_terneras15m",
            "actividad": "Antiparasitario primavera",
            "titulo": "Antiparasitario primavera recría · Terneras 15 meses",
            "tipoRecorrido": "aplicacion",
            "idCategoria": 3,  # Terneras 15 meses
            "mesDesde": 11,
            "mesHasta": 11,
            "diaTentativo": 15,
            "certezaInicial": "tentativo",
            "responsable": "Antonio Marcelo Sierra",
            "dosisClinica": "Ricobendazol por peso (~280 kg · carencia marbete A confirmar)",
            "fechaClinicaEstado": "A confirmar",
            "fuentePlan": "Decisiones #9 y #12 Sergio + Vet",
            "estadoConsenso": "confirmado",
            "nota": "Elegibilidad: hembras recría 12-15m recategorizadas (excluye al pie Id=1) | HPG + Ostertagia",
        },
        # --- NOVIEMBRE Y DICIEMBRE (Decisión #11: 1ª dosis Nov + 2ª dosis Dic) ---
        {
            "claveActividad": "clostrid_resp_alpie_m",
            "actividad": "Clostridiales y respiratorias",
            "titulo": "Clostridiales + Respiratorias (2 dosis) · Terneros al pie",
            "tipoRecorrido": "aplicacion",
            "idCategoria": 2,  # Terneros
            "mesDesde": 11,
            "mesHasta": 12,
            "diaTentativo": 15,
            "certezaInicial": "tentativo",
            "responsable": "Antonio Marcelo Sierra",
            "dosisClinica": "Bioclostrigen J5 + Biopoligen HS (1ª nov + 2ª dic, 21-30d)",
            "fechaClinicaEstado": "A confirmar",
            "fuentePlan": "Decisiones #11 y #12 Sergio + INTA cría + Vet",
            "estadoConsenso": "confirmado",
            "nota": "Elegibilidad: machos al pie >=2-3m (cohorte jul-oct) | Separar 1ª dosis (nov) y refuerzo (dic)",
        },
        {
            "claveActividad": "clostrid_resp_alpie_h",
            "actividad": "Clostridiales y respiratorias",
            "titulo": "Clostridiales + Respiratorias (2 dosis) · Terneras al pie",
            "tipoRecorrido": "aplicacion",
            "idCategoria": 1,  # Terneras
            "mesDesde": 11,
            "mesHasta": 12,
            "diaTentativo": 15,
            "certezaInicial": "tentativo",
            "responsable": "Antonio Marcelo Sierra",
            "dosisClinica": "Bioclostrigen J5 + Biopoligen HS (1ª nov + 2ª dic, 21-30d)",
            "fechaClinicaEstado": "A confirmar",
            "fuentePlan": "Decisiones #11 y #12 Sergio + INTA cría + Vet",
            "estadoConsenso": "confirmado",
            "nota": "Elegibilidad: hembras al pie >=2-3m (cohorte jul-oct) | Separar 1ª dosis (nov) y refuerzo (dic)",
        },
    ]

    if incluir_iatf_vacas:
        items.append({
            "claveActividad": "iatf_oct_vacas",
            "actividad": "Servicio / IATF",
            "titulo": "IATF octubre · Vacas (opcional configurable)",
            "tipoRecorrido": "trabajo",
            "subtipoTrabajo": "IATF",
            "idCategoria": 11,  # Vacas
            "mesDesde": 10,
            "mesHasta": 10,
            "diaTentativo": 10,
            "certezaInicial": "tentativo",
            "responsable": "Antonio Marcelo Sierra",
            "dosisClinica": "1 Kit Dispocel + 1 Semen + 1 Vaina (carencia pack A confirmar)",
            "fechaClinicaEstado": "A confirmar",
            "fuentePlan": "Decisiones #5 y #12 Sergio (configurable)",
            "estadoConsenso": "confirmado",
            "nota": "Elegibilidad: vacas habilitadas en campaña | IATF configurable año a año",
        })
    return items


def _tabla_existe(nombre: str) -> bool:
    from src.db.connection import fetch_one

    r = fetch_one("SELECT OBJECT_ID(?) AS oid", (f"dbo.{nombre}",))
    return bool(r and r["oid"] is not None)


def simular_carga_plan_2027(
    *,
    id_establecimiento: int = ESTABLECIMIENTO_LA_HERENCIA,
    incluir_iatf_vacas: bool = False,
) -> dict:
    """Simulación 100 % solo lectura: qué se crearía, reutilizaría, conflictos y pendientes."""
    from src.db.connection import fetch_all

    prods = catalogo_sanitario_2027()
    items = items_plantilla_2027(incluir_iatf_vacas=incluir_iatf_vacas)

    crear: list[dict] = []
    reutilizar: list[dict] = []
    conflictos: list[dict] = []
    pendientes: list[dict] = []

    # 1. Verificar tablas prerequisito y catálogo propio
    tiene_cat_propio = _tabla_existe("GanProductoSanitarioCatalogo")
    tiene_rubro_link = _tabla_existe("GanProductoSanitarioRubro")
    if not tiene_cat_propio or not tiene_rubro_link:
        pendientes.append({
            "tipo": "ddl",
            "clave": "ganaderia_catalogo_sanitario_20261203",
            "motivo": "Requiere aplicar previamente DDL aditivo de catálogo sanitario propio (con respaldo verificado).",
        })

    # 2. Verificar rubros aprobados en dbo.Rubros
    rubros_existentes: dict[int, str] = {}
    if _tabla_existe("Rubros"):
        ids_r = sorted(RUBROS_APROBADOS.keys())
        ph = ",".join("?" * len(ids_r))
        for r in fetch_all(f"SELECT IdRubro, Rubro FROM dbo.Rubros WHERE IdRubro IN ({ph})", tuple(ids_r)):
            rubros_existentes[int(r["IdRubro"])] = str(r["Rubro"])
    for rid, rnom in RUBROS_APROBADOS.items():
        if rid not in rubros_existentes:
            conflictos.append({
                "tipo": "rubro_faltante",
                "idRubro": rid,
                "motivo": f"Falta el rubro «{rnom}» (IdRubro={rid}) en dbo.Rubros.",
            })

    # 3. Verificar categorías requeridas en dbo.GanCategoria
    cats_existentes: set[int] = set()
    if _tabla_existe("GanCategoria"):
        cats_existentes = {int(r["IdCategoria"]) for r in fetch_all("SELECT IdCategoria FROM dbo.GanCategoria")}
    for it in items:
        cid = it.get("idCategoria")
        if cid is not None and cid not in cats_existentes:
            conflictos.append({
                "tipo": "categoria_faltante",
                "claveActividad": it["claveActividad"],
                "idCategoria": cid,
                "motivo": f"Falta IdCategoria={cid} en dbo.GanCategoria.",
            })

    # 4. Verificar separación estricta con vw_ProductosBase (ningún IdProducto 1001..1016 debe existir allí)
    ids_propuestos = [p["idProducto"] for p in prods]
    if _tabla_existe("vw_ProductosBase"):
        ph = ",".join("?" * len(ids_propuestos))
        solapados = fetch_all(
            f"SELECT IdProducto, Producto FROM dbo.vw_ProductosBase WHERE IdProducto IN ({ph})",
            tuple(ids_propuestos),
        )
        for s in solapados:
            conflictos.append({
                "tipo": "colision_vw_productos_base",
                "idProducto": int(s["IdProducto"]),
                "motivo": f"IdProducto={int(s['IdProducto'])} ya existe en vw_ProductosBase ({s['Producto']}).",
            })

    # 5. Estado actual de productos sanitarios y vínculos
    prods_actuales_id: dict[int, dict] = {}
    if _tabla_existe("GanProductoSanitario"):
        for r in fetch_all("SELECT IdProducto, Tipo, DosisPorCabeza, UnidadDosis, CarenciaDias FROM dbo.GanProductoSanitario"):
            prods_actuales_id[int(r["IdProducto"])] = r

    cat_actuales_clave: dict[str, dict] = {}
    if tiene_cat_propio:
        for r in fetch_all(
            "SELECT IdProducto, ClaveSanitaria, Nombre, AjustadoManual "
            "FROM dbo.GanProductoSanitarioCatalogo WHERE Anulado = 0"
        ):
            cat_actuales_clave[str(r["ClaveSanitaria"])] = r

    vinculos_actuales: set[tuple[int, int]] = set()
    if tiene_rubro_link:
        for r in fetch_all("SELECT IdProducto, IdRubro FROM dbo.GanProductoSanitarioRubro WHERE Anulado = 0"):
            vinculos_actuales.add((int(r["IdProducto"]), int(r["IdRubro"])))

    for p in prods:
        clave = p["claveSanitaria"]
        pid = p["idProducto"]
        prev_cat = cat_actuales_clave.get(clave)
        if prev_cat is not None:
            if int(prev_cat["IdProducto"]) != pid:
                conflictos.append({
                    "tipo": "colision_clave_producto",
                    "claveSanitaria": clave,
                    "motivo": f"Clave «{clave}» ya existe con IdProducto={prev_cat['IdProducto']} (propuesto {pid}).",
                })
            else:
                reutilizar.append({
                    "tipo": "producto",
                    "idProducto": pid,
                    "clave": clave,
                    "nombre": p["nombre"],
                    "motivo": "Ajuste manual preservado" if prev_cat.get("AjustadoManual") else "Ya existe en catálogo sanitario",
                })
        elif pid in prods_actuales_id:
            conflictos.append({
                "tipo": "colision_id_producto",
                "idProducto": pid,
                "claveSanitaria": clave,
                "motivo": f"IdProducto={pid} ya existe en GanProductoSanitario sin ficha en GanProductoSanitarioCatalogo.",
            })
        else:
            crear.append({
                "tipo": "producto",
                "idProducto": pid,
                "clave": clave,
                "nombre": p["nombre"],
                "unidad": p["unidadDosis"],
                "estadoDefinicion": p["estadoDefinicion"],
            })

        for v in p["rubros"]:
            rid = v["idRubro"]
            if (pid, rid) in vinculos_actuales:
                reutilizar.append({
                    "tipo": "vinculo_rubro",
                    "idProducto": pid,
                    "idRubro": rid,
                    "rubro": RUBROS_APROBADOS.get(rid, str(rid)),
                    "motivo": "Vínculo ya existente",
                })
            else:
                crear.append({
                    "tipo": "vinculo_rubro",
                    "idProducto": pid,
                    "idRubro": rid,
                    "rubro": RUBROS_APROBADOS.get(rid, str(rid)),
                    "esPrincipal": v["esPrincipal"],
                })

        if p.get("pendienteMotivo") or p["estadoDefinicion"] == "a_confirmar":
            pendientes.append({
                "tipo": "producto_a_confirmar",
                "idProducto": pid,
                "clave": clave,
                "nombre": p["nombre"],
                "motivo": p.get("pendienteMotivo") or "A confirmar",
            })

    # 6. Estado actual de la plantilla 2027 (TB06)
    plantilla_existente = None
    if _tabla_existe("GanPlantillaSanitaria"):
        existentes = fetch_all(
            "SELECT IdPlantilla, Version, Estado, Nombre FROM dbo.GanPlantillaSanitaria "
            "WHERE IdEstablecimiento = ? AND Nombre = ? AND Anulado = 0 ORDER BY Version DESC",
            (id_establecimiento, NOMBRE_PLANTILLA_2027),
        )
        if existentes:
            plantilla_existente = existentes[0]

    if plantilla_existente is not None:
        reutilizar.append({
            "tipo": "plantilla",
            "idPlantilla": int(plantilla_existente["IdPlantilla"]),
            "version": int(plantilla_existente["Version"]),
            "estado": plantilla_existente["Estado"],
            "nombre": plantilla_existente["Nombre"],
            "motivo": "Ya existe la versión de plantilla (se preservan ajustes manuales).",
        })
    else:
        crear.append({
            "tipo": "plantilla",
            "idEstablecimiento": id_establecimiento,
            "nombre": NOMBRE_PLANTILLA_2027,
            "estadoInicial": "borrador",
            "cantidadItems": len(items),
            "incluirIatfVacas": incluir_iatf_vacas,
        })

    for it in items:
        if it["tipoRecorrido"] == "campania" and it["estadoConsenso"] == "pendiente_oficial":
            pendientes.append({
                "tipo": "campania_por_ubicar",
                "claveActividad": it["claveActividad"],
                "titulo": it["titulo"],
                "motivo": "Fechas oficiales 2027 de Bolívar no publicadas (queda «Por ubicar»).",
            })

    return {
        "idEstablecimiento": id_establecimiento,
        "incluirIatfVacas": incluir_iatf_vacas,
        "crear": crear,
        "reutilizar": reutilizar,
        "conflictos": conflictos,
        "pendientes": pendientes,
        "resumen": {
            "productosACrear": sum(1 for x in crear if x["tipo"] == "producto"),
            "productosAReutilizar": sum(1 for x in reutilizar if x["tipo"] == "producto"),
            "vinculosACrear": sum(1 for x in crear if x["tipo"] == "vinculo_rubro"),
            "vinculosAReutilizar": sum(1 for x in reutilizar if x["tipo"] == "vinculo_rubro"),
            "plantillaACrear": sum(1 for x in crear if x["tipo"] == "plantilla"),
            "plantillaAReutilizar": sum(1 for x in reutilizar if x["tipo"] == "plantilla"),
            "totalConflictos": len(conflictos),
            "totalPendientes": len(pendientes),
        },
    }


def aplicar_carga_plan_2027(
    usuario: str | None,
    *,
    id_establecimiento: int = ESTABLECIMIENTO_LA_HERENCIA,
    incluir_iatf_vacas: bool = False,
    hook_post_catalogo: Callable[[], None] | None = None,
) -> dict:
    """Ejecuta la carga reproducible del catálogo sanitario + plantilla 2027 (borrador) en
    una única transacción atómica bajo `ganaderia_transaction("agenda")`.

    - NO publica la plantilla (queda `borrador`) ni genera tareas reales.
    - Si `simular_carga_plan_2027` detecta conflictos, aborta antes de escribir.
    - Si ocurre cualquier error a mitad de carga (incluido `hook_post_catalogo` en pruebas),
      hace rollback completo (cero carga parcial).
    - Repetir la carga no duplica productos, vínculos ni versiones y preserva ajustes manuales.
    """
    from src.db.connection import execute_write, fetch_one, ganaderia_transaction

    sim = simular_carga_plan_2027(
        id_establecimiento=id_establecimiento,
        incluir_iatf_vacas=incluir_iatf_vacas,
    )
    if sim["conflictos"]:
        raise ValueError(
            f"Carga abortada por {len(sim['conflictos'])} conflicto(s): "
            + "; ".join(c["motivo"] for c in sim["conflictos"])
        )
    if not _tabla_existe("GanProductoSanitarioCatalogo") or not _tabla_existe("GanProductoSanitarioRubro"):
        raise RuntimeError(
            "Falta aplicar el DDL aditivo `ganaderia_catalogo_sanitario_20261203` antes de cargar."
        )

    prods = catalogo_sanitario_2027()
    items = items_plantilla_2027(incluir_iatf_vacas=incluir_iatf_vacas)

    productos_creados = 0
    productos_reutilizados = 0
    productos_preservados_manual = 0
    vinculos_creados = 0
    vinculos_reutilizados = 0
    plantilla_creada = False
    id_plantilla = None
    version_plantilla = None

    with ganaderia_transaction("agenda"):
        for p in prods:
            pid = p["idProducto"]
            clave = p["claveSanitaria"]
            prev = fetch_one(
                "SELECT IdProducto, AjustadoManual FROM dbo.GanProductoSanitarioCatalogo "
                "WHERE ClaveSanitaria = ? AND Anulado = 0",
                (clave,),
            )
            if prev is not None:
                productos_reutilizados += 1
                if prev.get("AjustadoManual"):
                    productos_preservados_manual += 1
            else:
                execute_write(
                    "INSERT INTO dbo.GanProductoSanitario "
                    "(IdProducto, Tipo, DosisPorCabeza, UnidadDosis, CarenciaDias, FuenteCarencia, Usuario) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        pid,
                        p["tipo"],
                        p["dosisPorCabeza"],
                        p["unidadDosis"],
                        p["carenciaDias"],
                        p["fuenteCarencia"],
                        usuario,
                    ),
                )
                execute_write(
                    "INSERT INTO dbo.GanProductoSanitarioCatalogo "
                    "(IdProducto, ClaveSanitaria, Nombre, MarcaReferencia, FuenteVerificable, "
                    "EstadoDefinicion, NotaClinica, AjustadoManual, Usuario) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?)",
                    (
                        pid,
                        clave,
                        p["nombre"],
                        p["marcaReferencia"],
                        p["fuenteVerificable"],
                        p["estadoDefinicion"],
                        p["notaClinica"],
                        usuario,
                    ),
                )
                productos_creados += 1

            for v in p["rubros"]:
                rid = v["idRubro"]
                prev_v = fetch_one(
                    "SELECT IdVinculo FROM dbo.GanProductoSanitarioRubro "
                    "WHERE IdProducto = ? AND IdRubro = ? AND Anulado = 0",
                    (pid, rid),
                )
                if prev_v is not None:
                    vinculos_reutilizados += 1
                else:
                    execute_write(
                        "INSERT INTO dbo.GanProductoSanitarioRubro "
                        "(IdProducto, IdRubro, EsPrincipal, Nota, Usuario) "
                        "VALUES (?, ?, ?, ?, ?)",
                        (pid, rid, 1 if v["esPrincipal"] else 0, v.get("nota"), usuario),
                    )
                    vinculos_creados += 1

        if hook_post_catalogo is not None:
            hook_post_catalogo()

        prev_p = fetch_one(
            "SELECT IdPlantilla, Version, Estado FROM dbo.GanPlantillaSanitaria "
            "WHERE IdEstablecimiento = ? AND Nombre = ? AND Anulado = 0 ORDER BY Version DESC",
            (id_establecimiento, NOMBRE_PLANTILLA_2027),
        )
        if prev_p is not None:
            id_plantilla = int(prev_p["IdPlantilla"])
            version_plantilla = int(prev_p["Version"])
            plantilla_creada = False
        else:
            # Reutiliza el servicio TB06 `plantilla.crear_version` dentro de la misma transacción reentrante.
            res_p = plantilla.crear_version(
                {
                    "idEstablecimiento": id_establecimiento,
                    "nombre": NOMBRE_PLANTILLA_2027,
                    "nota": "Plan 2027 · 13 decisiones Sergio + Veterinario · IATF configurable · Vacunador seleccionable",
                    "items": items,
                },
                usuario,
            )
            id_plantilla = int(res_p["idPlantilla"])
            version_plantilla = int(res_p["version"])
            plantilla_creada = True

    return {
        "productosCreados": productos_creados,
        "productosReutilizados": productos_reutilizados,
        "productosPreservadosManual": productos_preservados_manual,
        "vinculosCreados": vinculos_creados,
        "vinculosReutilizados": vinculos_reutilizados,
        "plantillaCreada": plantilla_creada,
        "idPlantilla": id_plantilla,
        "versionPlantilla": version_plantilla,
        "estadoPlantilla": "borrador",
        "pendientes": sim["pendientes"],
    }
