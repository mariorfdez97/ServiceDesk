#!/usr/bin/env bash
set -euo pipefail

dir=$(cd -- "$(dirname -- "$0")/.." && pwd)

bash "$dir/instalar-systemd.sh"
sudo install -m 644 "$dir/servicedesk-nginx-https.conf" /etc/nginx/sites-available/servicedesk
sudo nginx -t
sudo systemctl reload nginx

cert=/etc/ssl/certs/servicedesk.crt
curl -fsS --max-time 8 --cacert "$cert" https://localhost/health
printf '\n'
