# Lector QR y aplicación instalable

El dashboard y las estaciones de servicio comparten el mismo lector. La primera apertura prefiere una cámara trasera. Tras conceder permiso, el selector muestra las cámaras que el navegador expone. El lector solicita foco continuo, permite ajustar el zoom y ofrece linterna cuando la cámara lo permite. La guía visual ayuda a centrar el QR completo sin cambiar el recorte del video que recibe ZXing.

La opción Leer QR desde una foto procesa el archivo en el dispositivo. Intenta la imagen completa y un recorte central a distintas escalas para códigos pequeños. Solo el texto decodificado se envía a la búsqueda normal. El archivo, los fotogramas y los identificadores de cámara no se envían a Django. El RUT manual sigue disponible en ambas pantallas.

El manifiesto está en /manifest.webmanifest. El service worker de /service-worker.js solo guarda archivos públicos enumerados y la página /sin-conexion/. Los POST pasan directamente por el navegador y Railway. El worker no guarda páginas autenticadas, listados ni exportaciones, y no reintenta o encola operaciones. Los cupos se contabilizan tras una confirmación del servidor.

La guía de instalación aparece con el botón Instalar aplicación. En iPad, abre Safari, usa Compartir y elige Añadir a pantalla de inicio. En Android, usa el comando de instalación del navegador si aparece. Verifica en los equipos objetivo la conmutación de lente, la lectura del carnet con y sin foto, y la recuperación del flujo al reconectar. Un equipo puede exponer controles distintos dentro de la app instalada y en la pestaña del navegador.
