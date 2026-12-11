# Perfil opcional con contenedores

El Dockerfile incluye `main.py`, `db.py`, `schemas.py` y `metrics.py`. Si ya tienes un archivo `.env` y un certificado, consérvalos. Para aplicar cambios al código ejecuta `docker compose build api` y `docker compose up -d` desde esta carpeta. Genera las credenciales de abajo solo en una instalación nueva.

Este Compose reproduce ServiceDesk en un entorno Linux separado. Incluye PostgreSQL, FastAPI, Nginx, Prometheus, Node Exporter, Blackbox Exporter, Alertmanager, el receptor local y Grafana. El despliegue principal de la VM sigue administrado mediante systemd. Los puertos de este perfil se publican en bucle local para que los dos entornos puedan distinguirse.

Desde este directorio, prepara tres contraseñas independientes y un certificado de laboratorio.

```bash
umask 077
printf 'POSTGRES_ADMIN_PASSWORD=%s\n' "$(openssl rand -hex 24)" > .env
printf 'SERVICEDESK_DB_PASSWORD=%s\n' "$(openssl rand -hex 24)" >> .env
printf 'GRAFANA_ADMIN_PASSWORD=%s\n' "$(openssl rand -hex 24)" >> .env
mkdir -p tls
openssl req -x509 -newkey rsa:3072 -days 365 -noenc -subj '/CN=localhost' \
  -addext 'subjectAltName=DNS:localhost,DNS:nginx,IP:127.0.0.1' \
  -keyout tls/servicedesk.key -out tls/servicedesk.crt
chmod 644 tls/servicedesk.crt
docker compose config --quiet
docker compose up -d --build
```

La web queda en `https://localhost:8443/`, Prometheus en `http://localhost:9091/` y Grafana en `http://localhost:3300/`. El usuario inicial de Grafana es `admin`. El valor correspondiente está en el archivo local `.env`.

```bash
curl --cacert tls/servicedesk.crt https://localhost:8443/health
docker compose ps
docker compose logs --tail=20 api
docker compose down
```

`docker compose down` conserva los volúmenes de datos. El script de inicialización de PostgreSQL solo se ejecuta al crear el volumen de la base. El emisor y el receptor de alertas se comunican en la red privada de Compose. La vista móvil autenticada y el temporizador de copias descritos en la memoria pertenecen al despliegue principal de systemd.
