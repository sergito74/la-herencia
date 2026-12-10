# Quickstart — validación 054

## Prerrequisitos
- Backend y frontend reiniciados con `launcher/LaHerencia.ps1 -Reiniciar -NoBrowser`.
- Tablas creadas con `backend/scripts/crear_tablas_estimador_054.py` (backup previo verificado).

## 1. Caso de referencia (SC-001)
`GET /api/estimador-costos/foto?idCultivo=3&idCampania=32&fechaCorte=2026-12-10`
- A ≈ US$ 27.211; B ≈ US$ 711 (órdenes 167 y 169, 88,63 ha a $13.000 / 1.621); C ≈ US$ 4.567 (protección 36,6 US$/ha × 88 + 8 cuotas de seguimiento a US$ 168,05).
- Total US$ 32.489 ± 1%, 369 US$/ha.
- No hay ningún renglón C de post-emergente (SC-004).

## 2. Pruebas automáticas
`cd backend && python -m pytest tests/test_estimador_costos_*.py -q`. Usan datos simulados: momentos del ciclo, tarifa, cuotas, siembra parcial y cotización faltante.

## 3. Pantalla
Producción → Estimador de costos: elegir Soja primera, 2026/2027.
- Cada renglón muestra su origen y ningún id interno.
- Quitar 2022/2023 de las referencias y ver que el bloque C cambia.
- Agregar una pasada manual de 20 US$/ha, guardar con comentario y volver a abrir la foto: el total es el mismo.
- Exportar a Excel y a imprimible: los totales coinciden con la pantalla.

## 3b. Avance contra la plantilla (SC-006)
`GET /api/estimador-costos/avance?idCultivo=3&idCampania=32&fechaCorte=2026-12-10`. Debe dar:
- presiembra y barbecho cumplidos (órdenes 150, 153 y 162);
- siembra cumplida (factura Santos 00001-00000085; la orden 168 sigue Planificada);
- post-emergente cumplido (orden 167);
- protección R3–R5 condicional, incluida en el total por defecto;
- seguimiento parcial, 4 de 12 cuotas.

## 3c. Informe (SC-007)
Desde la foto, "Ver informe" abre una pestaña nueva sin el menú de la aplicación. Descargar el PDF y el Excel: los totales y los estados coinciden con la pestaña.

## 4. Otros cultivos
Abrir el resumen de la campaña 2026/2027: deben aparecer Maíz, Maíz diferido, Soja primera, Sorgo, Girasol y Trigo, y la suma de las filas tiene que ser igual al total.

## 5. Compilación
`cd frontend && npm run build`.
