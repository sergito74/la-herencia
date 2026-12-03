# Verificación independiente de Agenda Sanitaria 053

Rama feat/053-agenda-sanitaria, base feb48d5. Árbol de implementación en curso el 01/12/2026.

- Pasaron las 10 pruebas de test_agenda.py con ODBC y red externa bloqueados. Se usó el ejecutor auditoria/052-pruebas-aisladas.py desde backend.
- El esquema de la agenda se ejecutó dos veces sobre el esquema de Ganadería 052 en tempdb de LaHerencia053DDLDec01, instancia privada comprobada inicialmente vacía. Las cuatro tablas se crearon y la transacción se revirtió.
- En LaHerencia053P1Dec01, con SQL Server LocalDB privado y datos sintéticos, persistieron el alta, la validación, la aprobación y el cierre de la revisación de toros. La consulta posterior falló con SQL 42S22 en los joins de Contactos y Establecimientos. El repositorio usa Contactos.[Razon Social] y Establecimientos.Id / Establecimiento en ganaderia/stock.py y ganaderia/router.py. Corregir el contrato de lectura y repetir el recorrido. Las dos instancias quedaron detenidas.
- Revisar además la serialización del cierre con reprogramación y anulación. En el borrador, estas últimas toman el recurso agenda y el cierre toma sanidad. La reutilización de una transacción activa en connection.py omite la adquisición anidada. Hace falta un recurso común para las mutaciones de una misma tarea, conservando la integración con Sanidad.

## Repetición tras corregir la lectura

- Con los nombres de columnas corregidos, auditoria/053-agenda-localdb.py pasó en LaHerencia053P1RetestDec01. Comprobó las cuatro tablas, alta, validación, aprobación, cierre, detalle con nombre del establecimiento y un seguimiento, con exactamente un trabajo veterinario y un animal observado persistidos.
- Reproducción desde backend con PYTHONPATH=. y LA_HERENCIA_LOCALDB_052 apuntando a una instancia privada nueva e iniciada: python ../auditoria/053-agenda-localdb.py. La instancia del control quedó detenida.
- La regresión anterior a esa corrección dio 224 aprobadas en tests/ganaderia y tests/test_auth_roles_campo.py, con ODBC y red externa bloqueados. Repetir los controles pertinentes tras cerrar el P1.
- Tras el cambio de bloqueo, el mismo control pasó en LaHerencia053LocksDec01. Una segunda sesión comprobó que tanto el recurso de agenda como el de sanidad se mantienen ocupados durante el cierre. Instancia detenida.

## Controles HTTP y de pantalla en curso

- Primera regresión con el contrato HTTP nuevo: 231 aprobadas y 5 fallidas con HTTP 403. No hubo intentos ODBC ni red externa. Las rutas nuevas quedan fuera de la lista de áreas autorizadas a Campo/Veterinario y el endpoint de validación no distingue a Miguel de Marcelo. Claude está ajustando los permisos acotados a la agenda y las pruebas negativas.
- La pantalla de agenda abre el ejercicio corriente con un estado sin setter, aunque el título dice 2027. Al 01/12/2026 eso consulta el año 2026 y no permite programar el piloto de 2027. Antes de cerrar P1, ofrecer selección de ejercicio y comprobar listado y alta de 2027.

## Permisos, año de trabajo y verificación de pantalla

- Se corrigieron los HTTP 403 del recorrido: Marcelo prepara y registra, Miguel puede validar y Sergio puede aprobar. Los casos negativos comprueban que Marcelo no puede validar y Miguel no puede aprobar ni usar los demás endpoints de escritura.
- La agenda abre en 2027 para el piloto y permite seleccionar el ejercicio. El control auditoria/053-agenda-pantalla.cjs pasó en Chrome a 390 px con API interceptada y tres sesiones sintéticas.
- El ciclo exige volver a validar una tarea reprogramada antes de aprobarla. Una tarea validada o aprobada puede editarse al volverla a dejar pendiente, con motivo registrado.

## 01/12/2026 · Cierre de verificación del primer recorrido

Rama feat/053-agenda-sanitaria, base feb48d5, cambios en el árbol de trabajo. El piloto de revisación de toros quedó verificado con datos sintéticos. Pasaron 240 pruebas de Ganadería y permisos. La compilación generó 67 páginas. En LocalDB privada se comprobaron el alta, las transiciones, el cierre, el detalle y el seguimiento, además de los dos bloqueos durante el cierre. Chromium verificó el ejercicio 2027 y las acciones por rol a 390 px. Las tareas reprogramadas requieren nueva validación clínica antes de aprobarse. Ver verificacion-codex-20261201.md. T018 cerrada. Producción y despliegue quedaron fuera de esta entrega.
