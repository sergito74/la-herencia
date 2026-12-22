# Validación: 058

1. Backup de WC y aplicar `backend/scripts/058_crear_entregas_portal.sql`.
2. `pytest backend/tests/features/entregas_granos`. Los fixtures por portal cubren alta, dedup por CTG, dedup contra la carga manual, imputación por calendario y anulación.
3. Reiniciar con `LaHerencia.ps1 -Reiniciar -NoBrowser`.
4. En Producción → Entregas de granos → «Leer portales»:
   - la lista de revisión muestra solo entregas 2026/27;
   - una segunda lectura no agrega nada.
5. Comparar con cada portal los kilos por grano: deben coincidir al kilo (SC-002).
6. Abrir Resultado de cultivo de trigo 2026/27: los kg entregados suman las entregas nuevas.
7. Abrir Grano en acopio: el saldo es entregado − LPG, y se puede abrir hasta cada CTG y cada LPG.
