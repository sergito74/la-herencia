# Relevamiento Lartirigoyen (22/12/2026, solo lectura; Sergio tildó el captcha)

**Pantalla**: Granos → «Entregas y Ventas» (`#/reportes/entregas-ventas`). Hay además «Resumen de Entregas y Ventas» e «Informe De Existencias AFIP».
**API**, con el token de la sesión y la misma forma `_fetch` del conector:
- `GET extranet/api/EntregasVentas/get?FechaDesde=MM/DD/AAAA&FechaHasta=MM/DD/AAAA&Especie=null&Cosecha=null`
- `GET extranet/api/EntregasVentas/getSaldos?...` (mismos parámetros)
- `GET extranet/api/EntregasVentas/resumen`
- `GET extranet/api/Especies/0/100000`: especies con sus cosechas (por ejemplo «2627»)

**Resultado**: desde el 01/01/2018 hasta hoy las tres consultas vienen vacías. Giamigli no tiene entregas registradas en Lartirigoyen. Las 4 filas viejas de Datos Cosecha con comprador Lartirigoyen son anteriores a lo que muestra el portal o se hicieron por otra cuenta.

**Decisión**: igual se implementa el lector, y deja registro si aparecen entregas. Como hoy no hay datos, la estructura del renglón no está confirmada: el lector registra el JSON crudo y la primera entrega real se revisa a mano. Depende del captcha cuando vence la sesión.
