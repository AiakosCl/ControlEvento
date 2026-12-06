# Contexto técnico de ControlEvento

## Inscripciones y titulares

`FamilyGroup.capacity` guarda el valor de Asistentes, incluido el trabajador que identifica al grupo. Todo cupo es titular. Por ejemplo, una capacidad de 4 permite hasta 4 registros por cada servicio habilitado. Este cambio no recalcula ni altera capacidades almacenadas.

## Servicios por evento

`ServiceDefinition` es el catálogo global. Su código es estable y se usa en las URL y en los registros históricos. El nombre y el orden se administran en **Servicios**. `presentation` es un objeto JSON opcional con las claves `icon` y `button_text`. Ambos valores son texto y se validan y escapan antes de mostrarse. La configuración JSON no controla saldos ni permisos.

`EventService` relaciona un servicio con un evento y almacena `enabled` y `requires_entry`. Cada combinación de evento y definición es única. Los eventos nuevos parten con Ingreso, Desayuno y Almuerzo. El administrador puede cambiar la selección desde **Configurar servicios**. El código reservado `entry` identifica el ingreso. La configuración impide habilitar un servicio que requiere ingreso si Ingreso está deshabilitado. Se conserva la relación al desactivar un servicio, junto con acceso a su historial. Se bloquea el cambio del requisito de ingreso mientras existan registros vigentes de ese servicio.

`Redemption.service` y `ServiceSlot.service` conservan los códigos de las operaciones originales. El servicio de registro comprueba la relación con el evento antes de aceptar nuevas operaciones. El panel calcula los totales de los servicios habilitados. El CSV conserva también las columnas de servicios que estuvieron asociados y tienen una relación histórica.

## Registro y anulación

`redeem` y `void_redemption` usan transacciones SQLite IMMEDIATE. Los reintentos usan un UUID único y no consumen cupos dos veces. Los saldos se calculan desde registros vigentes. Un servicio con ingreso previo tiene como techo la cantidad ya ingresada.

La anulación requiere un operador administrador, motivo, fecha y usuario. Conserva el movimiento original y marca sus cupos como liberados. La restricción de unicidad cubre los cupos vigentes por grupo, código de servicio y número. Luego se pueden reutilizar los números liberados. Una anulación repetida conserva el motivo original. Si anular ingresos dejaría servicios dependientes sin respaldo, primero deben anularse esas entregas. La comprobación incluye servicios deshabilitados.

## Pantallas y sonido

Los botones y las columnas de servicio se generan desde la configuración del evento. La estación QR consulta el grupo antes de confirmar una cantidad. En pantallas compatibles, el navegador activa el audio tras una interacción del operador. El tono de éxito lee el resultado de la confirmación del servidor. El tono de rechazo corresponde a un RUT inválido, QR no reconocido o RUT sin inscripción. El control de sonido se guarda por navegador, y el resultado de cada operación siempre se muestra en pantalla.

## Migración y comprobaciones

`0004_dynamic_services` crea el catálogo, relaciona los tres servicios históricos con cada evento y añade campos de auditoría inicialmente vacíos. Las capacidades, códigos, identificadores, fechas, operadores, movimientos y cupos previos conservan sus valores.

En una copia de la base local se compararon las filas antes y después de migrar: 2 eventos, 82 grupos, 218 cupos, 698 personas, 6 sectores, 2 cuentas, 4 movimientos y 16 cupos de servicio. También se verificaron la integridad SQLite y las claves foráneas. Estas cifras incluyen el evento de demostración.

Antes de desplegar en Railway, crea un respaldo consistente de su volumen SQLite. El comando de arranque aplica la migración al montar el volumen. Después de usar servicios personalizados o reutilizar cupos anulados, una reversión de esquema puede fallar por las restricciones anteriores. Para volver a la versión previa, coordina la restauración a partir del respaldo previo al despliegue y conserva por separado los registros nuevos.
