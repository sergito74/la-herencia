# Adicional de Marcelo Sierra

GET /api/remuneraciones/{idSalario}/adicional devuelve netoRecibo (importe de liquidación menos bonificación actual), adicional 30%, feriados 8,5%, redondeo, totalAdicional, totalACobrar, registrado, periodo, tieneCalculo y el asiento de caja asociado, si existe. Cada componente se redondea al múltiplo de $5. Para el adicional nuevo se propone el múltiplo de $1.000 más cercano, con los empates hacia arriba. Si ya hay un ajuste guardado, se devuelve ese ajuste.

POST al mismo recurso admite un cuerpo vacío o `redondeo` con signo y hasta dos decimales. Recalcula contra valores vigentes bajo bloqueo, valida los vínculos existentes y guarda el ajuste en la bonificación, el desglose y la auditoría. Guardar el adicional y registrar el pago son acciones independientes. El rol Lectura recibe 403 en escrituras.

POST en `/adicional/pago-caja` registra el pago en Caja Giamigli SA con la fecha y cuenta A o B elegidas. PUT en `/adicional/pago-caja/{idMovimiento}` modifica el asiento existente. Si tiene un pago asociado, ambos registros se actualizan en la misma transacción con el importe del adicional registrado. En un asiento histórico sin pago asociado se pueden corregir la fecha y la cuenta, y se conserva el importe.
