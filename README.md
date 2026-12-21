# ServiceDesk

Una aplicación para registrar incidencias y seguir la conversación de cada una. Si un proyector deja de dar señal, por ejemplo, se puede abrir la incidencia, marcarla como «En curso» y dejar escrito qué cable se ha probado.

La página está en HTML, CSS y JavaScript. Nginx sirve los ficheros de la web y reenvía las peticiones a FastAPI. La API guarda los datos en PostgreSQL.

## Probar la aplicación

La forma más corta de reproducir el servicio en Linux es [arrancar el entorno con Docker Compose](deploy/contenedores/README.md). Crea una base de datos propia y publica la web en `https://localhost:8443/`. Necesitas Docker con Compose, OpenSSL y curl.

Una vez arrancado, desde la raíz del proyecto puedes comprobar el recorrido de una incidencia con Python 3.

```bash
python3 pruebas/recorrido.py --compose
```

El script comprueba la salud de la API y crea una incidencia temporal. Le cambia el estado, comprueba que un cambio inválido se rechaza y añade un comentario. Al terminar la elimina y consulta de nuevo las dos rutas. Los códigos 422 y 404 de esos casos son los esperados.

En la instalación con systemd se ejecuta en la propia máquina con `python3 pruebas/recorrido.py`.

## Revisar las pruebas sin tocar los servicios

Si tienes los registros de los ensayos, indica la carpeta que contiene las fases 09, 12 y 14. Esta comprobación utiliza solo la biblioteca estándar de Python y lee los archivos sin modificar la base de datos.

```bash
python3 pruebas/evidencias.py evidencias/parte-2
```

El programa vuelve a contar las peticiones, compara los registros restaurados y busca en el receptor la huella de cada alerta. Muestra cuándo se recibió y cuándo se detectó en la consulta siguiente.

Para probar el diagnóstico de arranque con respuestas simuladas en Linux necesitas Bash y jq. No se reinicia la máquina.

```bash
bash pruebas/arranque.sh
```

## Dónde está cada parte

| Fichero o directorio | Contenido |
| --- | --- |
| [main.py](main.py) | Rutas HTTP y consultas SQL con parámetros |
| [schemas.py](schemas.py) y [db.py](db.py) | Validación de datos y conexión con PostgreSQL |
| [web/](web/) | Formularios, lista de incidencias y comentarios |
| [metrics.py](metrics.py) | Contadores de peticiones e histograma de duración |
| [deploy/monitorizacion/](deploy/monitorizacion/) | Prometheus, exportadores, panel de Grafana y alertas |
| [deploy/operacion/](deploy/operacion/) | Receptor de avisos, copias, restauración y ensayos de laboratorio |

## Cómo comprobar si responde

En `/docs` se pueden enviar peticiones desde Swagger UI. La especificación está en `/openapi.json`.

- `GET /api/ping` comprueba si FastAPI responde.
- `GET /health` ejecuta `SELECT 1` en PostgreSQL. Si la consulta falla, devuelve 503.
- `GET /metrics` ofrece los datos que recoge Prometheus en la red interna.

Si se puede leer `/metrics` pero falla `/health`, conviene comprobar primero la conexión con PostgreSQL. El panel de Grafana muestra por separado las dos señales.

## Cómo cambió la API

En la rama [evolucion-api](https://github.com/mariorfdez97/ServiceDesk/commits/evolucion-api/) se pueden comparar seis copias de trabajo. Por ejemplo, se ve [cuándo se añadió la comprobación de PostgreSQL](https://github.com/mariorfdez97/ServiceDesk/commit/ad8688819e74ced9fa03ff007a63b1ffaa72b853) y [cómo se dividió main.py en cuatro módulos](https://github.com/mariorfdez97/ServiceDesk/commit/d7769970b73efc11be800f75f0975cb01a629aa1). Las fechas de los títulos corresponden a las copias conservadas. La importación se hizo después.

## Instalación en la máquina virtual

La [guía de despliegue y operación](docs/operacion.md) explica qué instala cada script y dónde se consultan los fallos. Las plantillas de Nginx usan el dominio de ejemplo `servicedesk.example`. Sustitúyelo por el nombre incluido en el certificado de tu máquina.

El repositorio contiene el código y las plantillas. Los datos de la máquina de prácticas, las credenciales y los registros de los ensayos quedan fuera. Las pruebas que interrumpen servicios o generan carga se reservan para una máquina de laboratorio autorizada.
