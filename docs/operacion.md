# Instalación y operación en Ubuntu

Esta guía corresponde al despliegue con systemd. Para probar la aplicación desde cero en otro equipo resulta más sencillo usar [Compose](../deploy/contenedores/README.md).

## Qué necesita la API

En la máquina de prácticas se usaron Ubuntu 26.04, Python 3.14 y PostgreSQL 18. El instalador de la API necesita `python3-venv`, `curl`, `ss`, acceso a sudo y una cuenta de sistema llamada `servicedesk`, con su propio grupo y sin inicio de sesión.

Antes de ejecutar el instalador, PostgreSQL debe aceptar conexiones en `127.0.0.1:5432`. La base se llama `servicedesk`. El rol `servicedesk_app` consulta usuarios, crea y lee comentarios, y tiene permisos de lectura, alta, cambio y borrado en incidencias. El esquema y las concesiones se pueden consultar en [iniciar-db.sh](../deploy/contenedores/iniciar-db.sh). Ese script se ejecuta en una base nueva de Compose.

Desde la raíz del proyecto, en una máquina ya preparada, instala la API y comprueba su estado.

```bash
bash deploy/instalar-systemd.sh
systemctl status servicedesk-api
curl -i http://127.0.0.1:8000/health
```

El instalador copia la aplicación a `/opt/servicedesk`, crea el entorno virtual y reinicia la unidad. La primera vez pide la contraseña del rol. systemd la entrega al proceso con `LoadCredential`. Si el puerto 8000 está ocupado, comprueba si hay otra instancia de Uvicorn.

## Nginx y HTTPS

Copia la web desde `web/` a `/var/www/servicedesk/`. Adapta [la plantilla HTTPS](../deploy/servicedesk-nginx-https.conf) al dominio y al certificado del equipo. Las rutas de certificado y clave privada figuran al principio del segundo bloque `server`.

La ruta `/operacion/` requiere el [fragmento de Nginx](../deploy/operacion/servicedesk-operacion-nginx.conf) y el fichero de autenticación indicado en él. Si aún no tienes el receptor, deja fuera la directiva `include` de esa ruta. Antes de recargar Nginx ejecuta `sudo nginx -t`.

```bash
cert=/etc/ssl/certs/servicedesk.crt
curl -i --cacert "$cert" https://localhost/health
```

## Comprobar un reinicio

Para comparar dos arranques de la misma máquina guarda primero el identificador de Linux. Ejecuta las órdenes desde la raíz del proyecto.

```bash
mkdir -p evidencias/reinicio
cat /proc/sys/kernel/random/boot_id > evidencias/reinicio/boot-antes.txt
```

Tras el siguiente reinicio previsto, vuelve a la misma carpeta. Conserva el identificador anterior hasta ejecutar esta comprobación.

```bash
bash deploy/operacion/verificar-arranque evidencias/reinicio
```

El script necesita Bash, curl, jq, pg_isready y el certificado del despliegue. Comprueba los servicios, las respuestas de salud y los destinos de Prometheus por nombre. Si falta `servicedesk-health`, revisa la sonda HTTPS aunque el resto de destinos esté activo.

## Dónde mirar cuando falla una consulta

| Síntoma | Primera comprobación |
| --- | --- |
| 404 al consultar un ID | Busca la misma ruta en el registro de acceso de Nginx y en el diario de la API. Comprueba si la incidencia existe. |
| 502 desde Nginx | Consulta la unidad de la API y `/var/log/nginx/error.log`. Comprueba que Uvicorn escucha en 8000. |
| 503 en `/health` | Ejecuta `pg_isready` y revisa el clúster de PostgreSQL. |
| El proceso contesta, pero la web tarda | Compara el p95, la tasa de peticiones y el porcentaje de CPU en Grafana. |

```bash
systemctl is-active nginx servicedesk-api postgresql@18-main
journalctl -u servicedesk-api -n 40 --no-pager
journalctl -u postgresql@18-main -n 30 --no-pager
sudo tail -n 30 /var/log/nginx/error.log
```

Una vez corregida la causa, arranca el servicio afectado si sigue detenido y repite la consulta original.

## Monitorización

[Prometheus](../deploy/monitorizacion/prometheus.yml) consulta los destinos cada 15 segundos. El puerto 9100 corresponde a Node Exporter. La sonda de Blackbox Exporter en 9115 comprueba la dirección HTTPS de la aplicación. La API ofrece sus métricas en el puerto local 8000.

Los scripts de `deploy/monitorizacion/` corresponden a pasos diferentes del montaje. `instalar.sh` instala Prometheus y Node Exporter. `instalar-metricas.sh` actualiza la API y la configuración de Prometheus. `instalar-salud.sh` actualiza la API y Nginx en una máquina que ya tiene HTTPS. Antes de usarlos comprueba las rutas de los ficheros, incluido el certificado y las reglas.

Los ficheros de [Grafana](../deploy/monitorizacion/grafana/) definen el origen de datos, el proveedor y el panel. El receptor escucha en `127.0.0.1:9080` y recibe los avisos de Alertmanager en `/webhook`. La vista web se consulta en `/operacion/` con autenticación.

Para probar las reglas sin detener servicios, ejecuta desde la raíz del proyecto con `promtool` instalado.

```bash
cd deploy/monitorizacion/alertas
promtool check rules servicedesk.yml
promtool test rules servicedesk.test.yml
```

## Copia y restauración

Las unidades de [operación](../deploy/operacion/) buscan los scripts en `/opt/servicedesk-ops/`. Instala las unidades en `/etc/systemd/system/` y recarga systemd al modificarlas. El temporizador de copias se programa a las 03:00 y conserva siete volcados.

```bash
systemctl list-timers servicedesk-backup.timer
journalctl -u servicedesk-backup -n 20 --no-pager
sudo ls -1 /var/lib/servicedesk-backups
```

Elige un directorio de esa lista y pasa su ruta completa a `servicedesk-restore` como usuario `postgres`. El script comprueba la suma y el catálogo, crea `servicedesk_recovery` y restaura allí la copia. Si ya existe esa base, hace falta revisar su contenido antes de empezar otra recuperación.

Comprueba los datos con la API de recuperación en el puerto local 18000. Conserva la base principal hasta verificar que las incidencias y sus comentarios coinciden con los originales.

## Alcance de las pruebas

La medición de carga consulta la incidencia 3. En una base nueva hay que preparar ese registro o adaptar la ruta. Los ensayos de `prueba-incidentes.py` pueden detener servicios y consumir recursos. El de restauración crea y elimina datos temporales. Antes de ejecutar estos ensayos, confirma que trabajas en un laboratorio aislado y que no hay usuarios activos.
