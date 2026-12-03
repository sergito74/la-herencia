"""Verificación aislada en LocalDB desechable · Vista previa final Plan Sanitario 2027.

NO conecta a `WC` productivo ni a `LaHerencia`, ni toca archivos Access.
Prueba sobre una instancia privada desechable (`LaHerencia053Plan2027Final`):
1. Las 6 equivalencias de categorías mapean a `IdCategoria` existentes en `GanCategoria`
   sin perder condiciones de edad, sexo, destino ni antecedentes, y sin colisiones
   no resueltas en `(IdCategoria, mes, producto)`.
2. La plantilla TB06 conserva las reglas de elegibilidad en cada borrador generado.
3. Regenerar cualquiera de los 12 meses (ene–dic 2027) NO duplica borradores.
4. La IATF de octubre es configurable año a año (v1 solo vaquillonas vs v2 vaquillonas + vacas)
   sin sobrescribir borradores previos.
5. Las campañas oficiales conservan ambas opciones de vacunador seleccionables
   (FUNDEBO / Vacunador privado acreditado) y quedan «Por ubicar» (`fechaProgramada=None`)
   mientras las fechas 2027 de Bolívar no estén oficialmente publicadas.

Ejecutar con:
    RUN_LOCALDB_PLAN2027=1 pytest tests/ganaderia/test_plan_2027_preview_localdb.py -v
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from datetime import date
from pathlib import Path

import pyodbc
import pytest

from scripts import (
    ganaderia_agenda_20261201 as ddl_053,
    ganaderia_tablas_20261125 as ddl_052_e1,
    ganaderia_tablas_e2_20261127 as ddl_052_e2,
    ganaderia_tablero_jornadas_20261202 as ddl_tb05,
    ganaderia_tablero_plantilla_20261202 as ddl_tb06,
)
from src.db import connection
from src.features.ganaderia import agenda, plantilla, tablero

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_LOCALDB_PLAN2027") != "1",
    reason="Prueba aislada LocalDB Plan 2027 (ejecutar con RUN_LOCALDB_PLAN2027=1).",
)

INSTANCE = "LaHerencia053Plan2027Final"
DRIVER = "{ODBC Driver 17 for SQL Server}"


def _conn_str(database: str = "WC") -> str:
    return f"DRIVER={DRIVER};SERVER=(localdb)\\{INSTANCE};DATABASE={database};Trusted_Connection=yes;"


def _crear_base_minima(cur) -> None:
    for ddl in (
        "CREATE TABLE dbo.Establecimientos (Id int NOT NULL PRIMARY KEY, Establecimiento nvarchar(120) NOT NULL)",
        "CREATE TABLE dbo.Contactos (IdContacto int NOT NULL PRIMARY KEY, [Razon Social] nvarchar(120) NOT NULL)",
        "CREATE TABLE dbo.Rubros (IdRubro int IDENTITY(1,1) NOT NULL PRIMARY KEY, Rubro nvarchar(120) NOT NULL)",
        "CREATE TABLE dbo.Map_CultivoResultado (Id int IDENTITY(1,1) NOT NULL PRIMARY KEY, IdCultivo int NULL, Cultivo nvarchar(60) NULL)",
        "CREATE TABLE dbo.AuthRoles (IdRol int NOT NULL PRIMARY KEY, Nombre nvarchar(40) NOT NULL)",
        "CREATE TABLE dbo.AuthUsuarios (IdUsuario int NOT NULL PRIMARY KEY, NombreUsuario nvarchar(60) NOT NULL, PasswordHash nvarchar(200) NOT NULL, Nombre nvarchar(120) NOT NULL, Activo bit NOT NULL DEFAULT 1, IdRol int NOT NULL)",
    ):
        cur.execute(ddl)
    cur.execute("INSERT INTO dbo.Establecimientos (Id, Establecimiento) VALUES (1, N'La Herencia')")
    cur.execute("INSERT INTO dbo.AuthRoles (IdRol, Nombre) VALUES (1, N'Administrador'), (2, N'Campo'), (3, N'Veterinario')")
    cur.execute(
        "INSERT INTO dbo.AuthUsuarios (IdUsuario, NombreUsuario, PasswordHash, Nombre, Activo, IdRol) VALUES "
        "(1, N'sergio', N'x', N'Sergio', 1, 1), "
        "(2, N'sierra', N'x', N'Antonio Marcelo Sierra', 1, 2)"
    )


def _items_plan_2027(*, incluir_iatf_vacas: bool = False) -> list[dict]:
    """Ítems de la vista previa final Plan Sanitario 2027 (8 decisiones + revisión Veterinario)."""
    items = [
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
            "dosisClinica": "Refuerzo 1d Neumonía + 1d Clostridiales (marca a confirmar)",
            "fechaClinicaEstado": "A confirmar",
            "fuentePlan": "Decisión Sergio + SENASA ID electrónica + Excel 2026 + Vet",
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
            "dosisClinica": "Refuerzo 1d Neumonía + 1d Clostridiales (marca a confirmar)",
            "fechaClinicaEstado": "A confirmar",
            "fuentePlan": "Decisión Sergio + SENASA ID electrónica + Excel 2026 + Vet",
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
            "fuentePlan": "Decisión Sergio (abr-may) + Excel 2026 + Vet",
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
            "dosisClinica": "A confirmar (Cobrexilin Plus 5 ml vs Glypondin 4 ml)",
            "fechaClinicaEstado": "A confirmar",
            "fuentePlan": "Excel 2026 vs Det_Compras 2025-2026 + Vet",
            "estadoConsenso": "pendiente_miguel",
            "nota": "Elegibilidad: vacas adultas | Conflicto marca y carencia (0d vs 30d) a confirmar",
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
            "dosisClinica": "A confirmar (Cobrexilin Plus 4 ml vs Glypondin 3 ml)",
            "fechaClinicaEstado": "A confirmar",
            "fuentePlan": "Excel 2026 vs Det_Compras 2025-2026 + Vet",
            "estadoConsenso": "pendiente_miguel",
            "nota": "Elegibilidad: vaquillonas destino servicio (excluye venta Id=5) | Conflicto marca a confirmar",
        },
        # --- MAYO ---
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
            "dosisClinica": "3 ml SC/IM (1ª de 2d · Rotatec J5 · marca a confirmar)",
            "fechaClinicaEstado": "A confirmar (mover a mayo)",
            "fuentePlan": "Prospecto Rotatec J5 + INTA cría + Vet (parición jul-oct)",
            "estadoConsenso": "pendiente_miguel",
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
            "dosisClinica": "3 ml SC/IM (2ª dosis · Rotatec J5 · marca a confirmar)",
            "fechaClinicaEstado": "A confirmar",
            "fuentePlan": "Prospecto Rotatec J5 + INTA cría + Excel 2026",
            "estadoConsenso": "pendiente_miguel",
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
            "dosisClinica": "3 ml SC/IM (1d refuerzo · Rotatec J5 · 1 vs 2d a confirmar)",
            "fechaClinicaEstado": "A confirmar",
            "fuentePlan": "Prospecto Rotatec J5 + INTA cría + Excel 2026",
            "estadoConsenso": "pendiente_miguel",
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
            "dosisClinica": "A confirmar (1 ml/50 kg SC · Bagomectina 1% · HPG previo)",
            "fechaClinicaEstado": "A confirmar",
            "fuentePlan": "Excel 2026 + Det_Compras 2026 + Vet",
            "estadoConsenso": "pendiente_miguel",
            "nota": "Elegibilidad: machos recría 8-11m (destetados abr) | Carencia 35d (evitar L.A. 3,15% 122d)",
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
            "dosisClinica": "A confirmar (1 ml/50 kg SC · Bagomectina 1% · HPG previo)",
            "fechaClinicaEstado": "A confirmar",
            "fuentePlan": "Excel 2026 + Det_Compras 2026 + Vet",
            "estadoConsenso": "pendiente_miguel",
            "nota": "Elegibilidad: hembras recría 8-11m (destetadas abr) | Carencia 35d (evitar L.A. 3,15% 122d)",
        },
        # --- JUNIO, JULIO, AGOSTO ---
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
            "fuentePlan": "Excel 2026 + Vet (sin compras 2023-2026)",
            "estadoConsenso": "pendiente_miguel",
            "nota": "Elegibilidad: vacas gestantes/parición jul-oct | Producto y unidad (g/día vs kg/mes) a confirmar",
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
            "fuentePlan": "Excel 2026 + Vet (sin compras 2023-2026)",
            "estadoConsenso": "pendiente_miguel",
            "nota": "Elegibilidad: vaquillonas gestantes (excluye venta Id=5) | Producto y unidad a confirmar",
        },
        # --- AGOSTO Y SEPTIEMBRE (Decisión #4: Reproductivas pre-servicio) ---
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
            "dosisClinica": "5 ml SC (Bioabortogen H · 2 dosis ago+sep a confirmar)",
            "fechaClinicaEstado": "A confirmar",
            "fuentePlan": "Decisión #4 Sergio + INTA cría + Prospecto Bioabortogen H",
            "estadoConsenso": "pendiente_miguel",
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
            "fuentePlan": "Decisión #4 Sergio + INTA cría + Prospecto Bioabortogen H",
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
            "dosisClinica": "5 ml SC (Bioabortogen H · inclusión y 1 vs 2d a confirmar)",
            "fechaClinicaEstado": "A confirmar",
            "fuentePlan": "Decisión #4 Sergio + INTA cría + Vet",
            "estadoConsenso": "pendiente_miguel",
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
            "dosisClinica": "1 Kit Dispocel + 1 Semen + 1 Vaina (carencia pack a confirmar)",
            "fechaClinicaEstado": "A confirmar",
            "fuentePlan": "Decisión #5 Sergio (configurable) + Excel 2026 + Det_Compras",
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
            "fuentePlan": "Decisión #1 Sergio + SENASA Res. 711/2025 + Disp. 21/2026 + Disp. 27/2026",
            "estadoConsenso": "pendiente_oficial",
            "nota": "Elegibilidad: solo Terneros/as SIGSA (excluye Vaq/Nov/Toritos y recategorizados Id=3/4; confirmar al pie 1-4m) | Vacunador: FUNDEBO / Vacunador privado acreditado",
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
            "dosisClinica": "2 ml SC (1 dosis · Bio-Carbogen 2 / Providean a confirmar)",
            "fechaClinicaEstado": "Por ubicar (acta digital MDA PBA)",
            "fuentePlan": "Decisión #3 Sergio + MDA PBA (>8m) + Excel 2026",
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
            "dosisClinica": "A confirmar (Dectomax 1 ml/50 kg [1,5-2,5 ml] + Cacique 10 g)",
            "fechaClinicaEstado": "A confirmar",
            "fuentePlan": "Decisión Sergio (fin oct/ini nov) + Prospecto Dectomax/Cacique + Vet",
            "estadoConsenso": "pendiente_miguel",
            "nota": "Elegibilidad: machos al pie 1-4m (cohorte jul-oct) | Carencia Dectomax 50d / Cacique 3d",
        },
        {
            "claveActividad": "antiparasit_prim_novillitos",
            "actividad": "Antiparasitario primavera",
            "titulo": "Antiparasitario primavera recría · Novillitos",
            "tipoRecorrido": "aplicacion",
            "idCategoria": 4,  # Novillitos (recategorizados de Terneros +6m)
            "mesDesde": 11,
            "mesHasta": 11,
            "diaTentativo": 15,
            "certezaInicial": "tentativo",
            "responsable": "Antonio Marcelo Sierra",
            "dosisClinica": "A confirmar (Ricobendazol por peso ~300 kg · 10% vs 15%)",
            "fechaClinicaEstado": "A confirmar",
            "fuentePlan": "Excel 2026 + Det_Compras 2024 + Vet",
            "estadoConsenso": "pendiente_miguel",
            "nota": "Elegibilidad: machos recría 12-15m recategorizados (excluye al pie Id=2) | HPG + Ostertagia",
        },
        {
            "claveActividad": "antiparasit_prim_terneras15m",
            "actividad": "Antiparasitario primavera",
            "titulo": "Antiparasitario primavera recría · Terneras 15 meses",
            "tipoRecorrido": "aplicacion",
            "idCategoria": 3,  # Terneras 15 meses (recategorizadas de Terneras +8m)
            "mesDesde": 11,
            "mesHasta": 11,
            "diaTentativo": 15,
            "certezaInicial": "tentativo",
            "responsable": "Antonio Marcelo Sierra",
            "dosisClinica": "A confirmar (Ricobendazol por peso ~280 kg · 10% vs 15%)",
            "fechaClinicaEstado": "A confirmar",
            "fuentePlan": "Excel 2026 + Det_Compras 2024 + Vet",
            "estadoConsenso": "pendiente_miguel",
            "nota": "Elegibilidad: hembras recría 12-15m recategorizadas (excluye al pie Id=1) | HPG + Ostertagia",
        },
        # --- NOVIEMBRE Y DICIEMBRE (1ª dosis Nov + 2ª dosis Dic, sep. 21-30d) ---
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
            "dosisClinica": "A confirmar (2d sep. 21-30d: Nov 1ª + Dic 2ª · marca a confirmar)",
            "fechaClinicaEstado": "A confirmar",
            "fuentePlan": "Excel 2026 + Det_Compras 2024-2026 + INTA cría + Vet",
            "estadoConsenso": "pendiente_miguel",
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
            "dosisClinica": "A confirmar (2d sep. 21-30d: Nov 1ª + Dic 2ª · marca a confirmar)",
            "fechaClinicaEstado": "A confirmar",
            "fuentePlan": "Excel 2026 + Det_Compras 2024-2026 + INTA cría + Vet",
            "estadoConsenso": "pendiente_miguel",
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
            "dosisClinica": "1 Kit Dispocel + 1 Semen + 1 Vaina (carencia pack a confirmar)",
            "fechaClinicaEstado": "A confirmar",
            "fuentePlan": "Decisión #5 Sergio (configurable) + Excel 2026",
            "estadoConsenso": "confirmado",
            "nota": "Elegibilidad: vacas habilitadas en campaña | IATF configurable año a año",
        })
    return items


@pytest.fixture(scope="module")
def localdb_plan2027():
    subprocess.run(["sqllocaldb", "stop", INSTANCE, "-k"], capture_output=True)
    subprocess.run(["sqllocaldb", "delete", INSTANCE], capture_output=True)
    r = subprocess.run(["sqllocaldb", "create", INSTANCE, "-s"], capture_output=True)
    assert r.returncode == 0, f"No se pudo crear LocalDB: {r.stderr}"

    tmpdir = tempfile.mkdtemp(prefix="lh_plan2027_")
    old_cs = connection.CONNECTION_STRING
    old_db = connection.DATABASE
    try:
        mdf = str(Path(tmpdir) / "WC_plan2027.mdf")
        ldf = str(Path(tmpdir) / "WC_plan2027_log.ldf")
        with pyodbc.connect(_conn_str("master"), autocommit=True) as cn_m:
            cn_m.cursor().execute(
                f"CREATE DATABASE [WC] ON (NAME = N'WC_plan2027', FILENAME = N'{mdf}') "
                f"LOG ON (NAME = N'WC_plan2027_log', FILENAME = N'{ldf}')"
            )
        with pyodbc.connect(_conn_str("WC"), autocommit=False) as cn:
            cur = cn.cursor()
            _crear_base_minima(cur)
            ddl_052_e1.aplicar(cur)
            ddl_052_e2.aplicar(cur)
            ddl_053.aplicar(cur)
            ddl_tb05.aplicar(cur)
            ddl_tb06.aplicar(cur)
            cn.commit()

        connection.CONNECTION_STRING = _conn_str("WC")
        connection.DATABASE = "WC"
        yield _conn_str("WC")
    finally:
        connection.CONNECTION_STRING = old_cs
        connection.DATABASE = old_db
        subprocess.run(["sqllocaldb", "stop", INSTANCE, "-k"], capture_output=True)
        subprocess.run(["sqllocaldb", "delete", INSTANCE], capture_output=True)
        shutil.rmtree(tmpdir, ignore_errors=True)


def test_vista_previa_final_plan_2027_aislada(localdb_plan2027):
    # 1. Verificar que las 14 categorías reales existen en GanCategoria de la base aislada
    cats = connection.fetch_all("SELECT IdCategoria, Nombre FROM dbo.GanCategoria ORDER BY IdCategoria")
    mapa_cats = {int(c["IdCategoria"]): c["Nombre"] for c in cats}
    for req_id in (1, 2, 3, 4, 5, 6, 7, 9, 11, 12, 14):
        assert req_id in mapa_cats, f"Falta IdCategoria={req_id} en GanCategoria"

    # 2. Crear plantilla v1 (IATF solo vaquillonas por defecto) y publicarla SOLO en LocalDB desechable
    items_v1 = _items_plan_2027(incluir_iatf_vacas=False)
    v1 = plantilla.crear_version(
        {
            "idEstablecimiento": 1,
            "nombre": "Plan Sanitario 2027 · Vista previa final (v1)",
            "nota": "Validación interna con Agente Veterinario · 8 decisiones Sergio",
            "items": items_v1,
        },
        "sergio",
    )
    assert v1["version"] == 1
    assert v1["cantidadItems"] == len(items_v1)
    plantilla.publicar_version(v1["idPlantilla"], "sergio")

    # 3. Generar los 12 meses de 2027 y verificar conservación de elegibilidad + campañas «Por ubicar»
    total_creados = 0
    creados_por_mes: dict[int, list[dict]] = {}
    for mes in range(1, 13):
        res = plantilla.generar_mes(1, 2027, mes, "sergio")
        creados_por_mes[mes] = res["creados"]
        total_creados += len(res["creados"])
        assert len(res["omitidos"]) == 0

    # 29 ítems base: sales (2 items × 3 meses = +4) + reprod vaq (1 × 2 = +1) + clostrid/resp (2 × 2 = +2) = 36 borradores
    assert total_creados == 36
    assert len(creados_por_mes[1]) == 0
    assert len(creados_por_mes[2]) == 0
    assert len(creados_por_mes[3]) == 1   # Brucelosis Cepa 19 pasada única marzo (Decisión #11)
    assert len(creados_por_mes[4]) == 8   # Aftosa 1ª, Destete M/H, Tacto V/Vaq, Sangrado, Cobre V/Vaq
    assert len(creados_por_mes[5]) == 1   # Preparto Diarrea 1ª Vaq
    assert len(creados_por_mes[6]) == 8   # Preparto Diarrea 2ª Vaq + Vacas, Rev Toros/Toritos, Antiparasit M/H, Sales V/Vaq
    assert len(creados_por_mes[7]) == 2   # Sales V/Vaq
    assert len(creados_por_mes[8]) == 3   # Sales V/Vaq + Reprod Vaq 1ª
    assert len(creados_por_mes[9]) == 3   # Reprod Vaq 2ª + Vacas + Toros
    assert len(creados_por_mes[10]) == 1  # IATF Vaq (solo vaquillonas en v1)
    assert len(creados_por_mes[11]) == 7  # Aftosa 2ª, Carbunclo, Castración, Antiparasit Nov/Ter15m, Clostrid/Resp M/H 1ª
    assert len(creados_por_mes[12]) == 2  # Clostrid/Resp M/H 2ª

    # 4. Regenerar TODOS los 12 meses: debe devolver 0 creados y 36 omitidos (idempotencia estricta)
    total_omitidos_re = 0
    for mes in range(1, 13):
        res_re = plantilla.generar_mes(1, 2027, mes, "sergio")
        assert len(res_re["creados"]) == 0, f"Duplicó borradores al regenerar mes {mes}"
        total_omitidos_re += len(res_re["omitidos"])
    assert total_omitidos_re == 36

    # 5. Verificar en las tareas generadas que se conservan reglas de elegibilidad, vacunador seleccionable y «Por ubicar»
    tareas_2027 = agenda.tareas(ejercicio=2027, id_establecimiento=1)["items"]
    assert len(tareas_2027) == 36

    campanias = [t for t in tareas_2027 if t["tipoRecorrido"] == "campania"]
    assert len(campanias) == 4  # Aftosa 1ª, Brucelosis Cepa 19, Aftosa 2ª, Carbunclo anual
    for c in campanias:
        assert c["fechaProgramada"] is None, f"Campaña oficial {c['titulo']} no debe tener fecha inventada"
        assert "FUNDEBO" in c["responsable"] and "Vacunador privado acreditado" in c["responsable"]
        assert "Elegibilidad:" in (c["nota"] or "")

    # Verificar que toda tarea generada conserva explícitamente la regla de elegibilidad en Nota
    for t in tareas_2027:
        assert "Elegibilidad:" in (t["nota"] or ""), f"Tarea {t['titulo']} perdió regla de elegibilidad"
        assert t["estado"] == "prevista"

    # Verificar proyección en Tablero de Sanidad
    tab = tablero.tablero(2027, "calendario", hoy=date(2027, 4, 1), id_establecimiento=1)
    assert len(tab["porUbicar"]) == 4  # Las 4 campañas oficiales quedan en «Por ubicar»

    # 6. Probar configurabilidad de IATF octubre (v2 suma Vacas sin duplicar el borrador ya creado de Vaquillonas)
    items_v2 = _items_plan_2027(incluir_iatf_vacas=True)
    v2 = plantilla.crear_version(
        {
            "idEstablecimiento": 1,
            "nombre": "Plan Sanitario 2027 · Vista previa final (v2 con IATF Vacas)",
            "nota": "Configuración anual: IATF Vaquillonas + Vacas",
            "items": items_v2,
        },
        "sergio",
    )
    assert v2["version"] == 2
    plantilla.publicar_version(v2["idPlantilla"], "sergio")

    res_oct_v2 = plantilla.generar_mes(1, 2027, 10, "sergio")
    assert len(res_oct_v2["creados"]) == 1
    assert res_oct_v2["creados"][0]["claveActividad"] == "iatf_oct_vacas"
    assert len(res_oct_v2["omitidos"]) == 1
    assert res_oct_v2["omitidos"][0]["claveActividad"] == "iatf_oct_vaq"

    # Repetir octubre con v2: 0 creados, 2 omitidos
    res_oct_v2_re = plantilla.generar_mes(1, 2027, 10, "sergio")
    assert len(res_oct_v2_re["creados"]) == 0
    assert len(res_oct_v2_re["omitidos"]) == 2
