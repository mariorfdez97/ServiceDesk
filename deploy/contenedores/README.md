# ServiceDesk con Docker Compose

El entorno levanta nueve contenedores y guarda los datos en volúmenes propios. Los puertos publicados solo escuchan en el equipo local.

## Primer arranque

Desde la raíz del repositorio entra en esta carpeta.

```bash
cd deploy/contenedores
```

En una instalación nueva genera las contraseñas y el certificado. Si ya tienes `.env` y la carpeta `tls/`, conserva ambos y pasa al arranque. Cambiar las contraseñas del fichero no actualiza las de una base que ya existe.

```bash
umask 077
(
  set -eC
  {
    echo "POSTGRES_ADMIN_PASSWORD=$(openssl rand -hex 24)"
    echo "SERVICEDESK_DB_PASSWORD=$(openssl rand -hex 24)"
    echo "GRAFANA_ADMIN_PASSWORD=$(openssl rand -hex 24)"
  } > .env
)
mkdir -p tls
```

```bash
openssl req -x509 -newkey rsa:3072 -days 365 -noenc -subj '/CN=localhost' \
  -addext 'subjectAltName=DNS:localhost,DNS:nginx,IP:127.0.0.1' \
  -keyout tls/servicedesk.key -out tls/servicedesk.crt
chmod 644 tls/servicedesk.crt
```

## Arranque y comprobación

```bash
docker compose config --quiet
docker compose up -d --build
docker compose ps
curl --cacert tls/servicedesk.crt https://localhost:8443/health
```

Espera a que PostgreSQL figure como `healthy`. Al terminar el arranque, la última orden devuelve `{"status":"ok","database":"ok"}`. El certificado es autofirmado. El navegador puede avisar de que aún no confía en él.

| Servicio | Dirección |
| --- | --- |
| Web | https://localhost:8443/ |
| Documentación de la API | https://localhost:8443/docs |
| Prometheus | http://localhost:9091/ |
| Grafana | http://localhost:3300/ |

El usuario inicial de Grafana es `admin`. La contraseña corresponde al valor de `GRAFANA_ADMIN_PASSWORD` del fichero local. Alertmanager entrega los avisos al receptor dentro de la red de Compose.

Si falla el arranque consulta los últimos mensajes de los tres servicios que intervienen en una petición.

```bash
docker compose logs --tail=20 db api nginx
```

## Parada

```bash
docker compose down
```

La orden conserva los volúmenes. PostgreSQL solo ejecuta `iniciar-db.sh` la primera vez que inicializa su volumen. La vista de avisos protegida por Nginx y las copias con temporizador pertenecen al [despliegue con systemd](../../docs/operacion.md).
