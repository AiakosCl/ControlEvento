# LectorQR · Control de actividad

Aplicación Django y SQLite para operar desde teléfonos. Cada inscripción corresponde al grupo familiar de un trabajador, identificado por su RUT. Los sectores corresponden a AreaID de la planilla.

## Operación desde las pantallas

1. En el panel, pulsa **Crear evento**, indica nombre y fecha. Se asigna un código único e inmutable.
2. En **Cargar lista**, descarga la plantilla y sube los asistentes al evento seleccionado. **Personal → Carga masiva** tiene su propia plantilla. El Excel anterior de tres hojas se admite en eventos sin inscripciones.
3. **Personal** abre /personal/: búsqueda por RUT/nombre, paginación, nueva persona, edición y eliminación con confirmación. Solo administradores. El RUT de personas inscritas no se puede cambiar; la eliminación se bloquea si hay inscripciones. Los nombres del maestro se pueden editar; las inscripciones conservan su nombre histórico.
4. En **Lista de asistentes**, los administradores pueden agregar un grupo seleccionando al trabajador del maestro, su sector y los cupos (incluido el trabajador). Se puede filtrar el selector por nombre o RUT. También pueden editar o eliminar inscripciones sin servicios. Si hay registros, no se cambia el trabajador/sector ni se permite eliminar; los cupos pueden ajustarse sin bajar de lo ya utilizado. Las operaciones se serializan con las entregas para proteger el saldo.
5. Crea servicios desde **Servicios** y asígnalos desde **Configurar servicios** en el evento. Para atender con QR, abre el servicio desde el panel. La pantalla intenta abrir la cámara y muestra el total registrado frente a los cupos del evento, los pendientes y el historial paginado. Escanear busca al trabajador y muestra su grupo, cupos inscritos, ingresos y saldo del servicio seleccionado. Indica la cantidad y confirma: solo entonces se descuenta; después se vuelve a abrir el lector para el siguiente trabajador. Si el QR no se reconoce o la cámara no está disponible, hay búsqueda manual de respaldo. Aplica el requisito de ingreso configurado para ese servicio. El servicio se toma de la pantalla activa, evitando registrar otro por un campo manipulado.
6. Los registros están separados por evento y servicio. La pantalla muestra los datos al cargar/buscar/confirmar; Actualizar obtiene los últimos movimientos. No hay refresco automático de otros dispositivos.
7. El panel permite abrir eventos por su código. El código identifica un evento, no sustituye el acceso de operadores.

El evento importado conserva sus 76 grupos y 208 cupos y recibió el código EVT-00000002. La demostración permanece separada.

## Reglas implementadas

- Asistentes incluye al trabajador. Todos los cupos inscritos son titulares y cada servicio tiene su propio saldo.
- Se permiten registros parciales. Cada servicio nunca puede superar los cupos inscritos.
- Un servicio que requiere ingreso previo tampoco puede superar los ingresos ya registrados.
- La pantalla pide confirmación y muestra el historial con fecha, hora y operador.
- Un identificador de solicitud evita descontar dos veces por reintentos.
- Transacciones SQLite IMMEDIATE serializan las escrituras; los cupos numerados tienen una restricción de unicidad por grupo y servicio.
- La identidad individual del acompañante no se registra: se garantiza el límite del grupo, no que una persona determinada no utilice dos de esos cupos.
- Se requiere conexión. No se confirman entregas sin respuesta del servidor.
- Un administrador puede anular un movimiento desde el historial, con motivo y liberación de sus cupos. Consulta [el contexto técnico](docs/contexto-tecnico.md) para el modelo de servicios y la migración.

## Ejecutar localmente

En VS Code para macOS, abre la carpeta que contiene `manage.py` y crea una terminal integrada nueva. El proyecto configura el entorno virtual y el modo de desarrollo para esa terminal.

```sh
python manage.py runserver
```

Desde otra terminal puedes usar `sh dev.sh`. En VS Code también está la tarea **Django: iniciar servidor local**. Abre [http://127.0.0.1:8000/](http://127.0.0.1:8000/) e ingresa con tu cuenta local. Para detener el servidor, pulsa Ctrl+C.

El comando usa el entorno `.venv`, activa el modo de desarrollo para ese proceso y apunta a `db.sqlite3` en el proyecto. Si estás preparando una copia nueva, usa Python 3.13:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
sh dev.sh migrate
sh dev.sh createsuperuser
```

Para probar con datos ficticios, ejecuta `sh dev.sh seed_demo`. La demostración usa el RUT 12.345.678-5.

Haz los cambios y las pruebas en esta copia local antes de publicarlos. El titular del proyecto decide cuándo subir a GitHub y desplegar en Railway. `.env.example` documenta las variables de configuración.

Los administradores crean operadores en /admin/ usando el modelo Usuarios. Un operador activo sin permisos de staff puede buscar, registrar y exportar. Para importar se requiere staff. Usar una cuenta por operador para mantener trazabilidad.

## Importación de Excel

Después de crear un evento, desde “Cargar lista al evento”, disponible para administradores, cargar un XLSX de hasta 5 MB con estos encabezados exactos:

| Hoja | Encabezados |
| --- | --- |
| Asistentes | AreaID, PersonaID, Asistentes |
| Maestro | PersonaID, Nombre |
| Areas | AreaID, NombreArea |

También se puede importar por terminal:

```sh
DJANGO_DEBUG=1 .venv/bin/python manage.py import_attendees /ruta/BaseAsistentes.xlsx --name "Actividad empresa" --date 2026-12-04
```

La fecha es la de la actividad; reemplazar el ejemplo por la fecha real.

En la interfaz, cada carga se asocia a un evento previamente creado y sin inscripciones. Guarda todo Maestro en control_personnel (RUT único), todo Areas en control_sector (código único) y Asistentes en control_familygroup, vinculada a persona y área. Se incluyen personas y áreas sin inscripciones. Las recargas actualizan nombres de los maestros sin borrar registros ausentes. Las inscripciones anteriores conservan su nombre/RUT histórico; los nombres de áreas muestran el valor actual del maestro. El personal se mantiene en /personal/; las áreas se consultan en /admin/control/sector/. Para otra lista, crear otro evento. En terminal puede usarse --event-code CODIGO; la alternativa --name y --date crea un evento nuevo. La fila de total se excluye y se concilia con la suma. Se normalizan RUT y se valida su dígito verificador; se rechazan cantidades inválidas, referencias inexistentes e inscripciones repetidas. Los duplicados del maestro con nombre idéntico se omiten; los nombres contradictorios detienen toda la importación.

### Hallazgos de BaseAsistentes.xlsx

Se revisaron 76 inscripciones y 208 cupos titulares. Los 76 RUT inscritos tienen dígito válido y están en el maestro; todos sus sectores existen.

La carga real fue completada por indicación del usuario: se conservaron las filas originales 308 y 392, y se excluyeron las filas 355 y 395. Se importaron 695 personas únicas, 4 áreas y 76 grupos familiares. Un duplicado con nombre idéntico se guardó una sola vez. El maestro también contiene 3 personas ficticias de la demostración, en total 698.

| Sector | Grupos | Cupos |
| --- | ---: | ---: |
| 3700 | 10 | 28 |
| EILA-Huechun | 7 | 22 |
| Hilton | 7 | 21 |
| Saladillo | 52 | 137 |

El Excel y la base SQLite están excluidos del repositorio.

## Lectura QR

El lector ZXing Browser 0.1.5 se sirve desde el propio proyecto; no carga el código de un CDN durante la operación. Licencia en static/vendor/ZXING-LICENSE.

El navegador pide acceso a la cámara. Se necesita HTTPS en teléfonos; localhost sirve para desarrollo en el mismo equipo. Abrir una dirección HTTP de la red local desde un teléfono normalmente no habilita la cámara.

Se reconoce un RUT textual o una URL de registrocivil.cl y sus subdominios con un único parámetro RUN/RUT. Solo se interpreta el texto: no se abre el enlace, ni se envían datos a Registro Civil. Los formatos desconocidos pasan a búsqueda manual. El RUT se valida en el servidor.

Las pantallas por servicio reutilizan el lector local y el mismo parser validado en servidor. No se registran entregas por el solo hecho de leer un QR; la cantidad requiere confirmación.

**Pendiente de aceptación:** probar QR reales de las versiones de cédula que se usarán y la cámara en Safari/iOS y Chrome/Android. El parser actual no garantiza compatibilidad con todas las cédulas; la revisión local comprobó la búsqueda manual, no el hardware de cámara. Leer un QR no acredita la autenticidad del documento.

## Verificación

```sh
export DJANGO_DEBUG=1
.venv/bin/python manage.py collectstatic --noinput
.venv/bin/python manage.py test
.venv/bin/python manage.py makemigrations --check --dry-run
```

45 pruebas: mantenimiento de asistentes, saldos y atención QR por servicio, asociación por evento, protección de registros y creación/código de eventos, carga a evento existente, mantenimiento del personal, protección de inscritos, permisos, comando de importación y maestros completos, recargas sin duplicados, conservación del nombre histórico, conflictos con detalle y importación atómica, duplicados y conflictos, RUT, aislamiento por actividad, acceso, CSRF, registros parciales, límites, ingreso previo, exportación y solicitudes simultáneas. Las pruebas usan test.sqlite3, separado de la base activa; no ejecutar dos suites a la vez en la misma carpeta.

La revisión de navegador comprobó inicio/cierre de sesión, búsqueda, confirmación de cuatro ingresos, historial y habilitación de alimentos; se revisó el ajuste a ancho móvil.

## GitHub y Railway

El proyecto incluye Dockerfile, railway.json y start.sh. El despliegue no se ha publicado ni se ha creado un repositorio remoto.

1. Subir el código a un repositorio privado de GitHub, excluyendo Excel, bases, work/ y variables secretas.
2. Crear un servicio Railway desde ese repositorio.
3. Agregar un volumen persistente montado en /data.
4. Configurar estas variables:
   - DJANGO_DEBUG=0
   - DJANGO_SECRET_KEY: valor aleatorio privado, de al menos 50 caracteres.
   - DJANGO_ALLOWED_HOSTS: dominio del servicio, sin https://.
   - DJANGO_CSRF_TRUSTED_ORIGINS: https:// seguido del dominio.
   - SQLITE_PATH=/data/evento.sqlite3
5. Mantener **una sola réplica**. El proceso usa un worker y cuatro threads, con una sola base en el volumen.
6. Desplegar y abrir el dominio HTTPS. No sobrescribir el comando de inicio: ejecuta migraciones cuando el volumen ya está montado.
7. Crear el administrador desde una terminal del contenedor del servicio: python manage.py createsuperuser. Usar acceso al contenedor desplegado, no una ejecución local que no vea el volumen.
8. Importar el Excel corregido desde la interfaz y crear los operadores.
9. Configurar respaldos del volumen y comprobar una restauración antes de la actividad.

Generar una clave, sin guardarla en el repositorio:

```sh
.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(64))'
```

El contenedor prepara los archivos estáticos durante la construcción. La base se crea y migra al iniciar, cuando /data ya está disponible. Sin volumen persistente, un nuevo despliegue puede perder los datos. La aplicación redirige a HTTPS y usa cookies seguras en producción.

Referencias: [volúmenes Railway](https://docs.railway.com/volumes), [SQLite en Django](https://docs.djangoproject.com/en/5.2/ref/databases/#sqlite-notes), [cámara en navegadores](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia).

## Respaldo consistente de SQLite

```sh
DJANGO_DEBUG=1 .venv/bin/python manage.py backup_sqlite work/respaldo-actividad.sqlite3
```

Usa la API de respaldo de SQLite y verifica integridad. El destino debe ser nuevo. En Railway ejecutar en el contenedor con un destino en /data y copiar después a un almacenamiento externo privado. Conservar los respaldos fuera de la misma máquina.

Para restaurar: detener la aplicación y todas las conexiones; guardar aparte la base actual junto con sus archivos WAL/SHM; colocar el respaldo como la base configurada; iniciar y conciliar los conteos. No copiar únicamente el archivo activo mientras hay escrituras. La prueba local verificó la integridad de un respaldo; falta ensayar la restauración en el entorno de despliegue.
