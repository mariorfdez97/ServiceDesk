#!/usr/bin/env bash
set -euo pipefail

project=$(cd -- "$(dirname -- "$0")/.." && pwd)
destination=/opt/servicedesk
credential_dir=/etc/servicedesk
unit=servicedesk-api.service

sudo -v
sudo install -d -m 755 "$destination" "$destination/web" "$destination/web/assets"
sudo install -d -m 700 "$credential_dir"
for file in db.py schemas.py metrics.py main.py; do
    sudo install -m 644 "$project/$file" "$destination/$file"
done
sudo install -m 644 "$project/requirements.txt" "$destination/requirements.txt"
sudo install -m 644 "$project/web/index.html" "$destination/web/index.html"
sudo install -m 644 "$project/web/assets/app.js" "$destination/web/assets/app.js"
sudo install -m 644 "$project/web/assets/styles.css" "$destination/web/assets/styles.css"
sudo python3 -m venv "$destination/.venv"
sudo "$destination/.venv/bin/python" -m pip install --only-binary=:all: -r "$destination/requirements.txt"
sudo install -m 644 "$project/deploy/$unit" "/etc/systemd/system/$unit"
sudo systemd-analyze verify "/etc/systemd/system/$unit"

# La primera instalación pide la clave. Los despliegues posteriores la reutilizan.
if ! sudo test -s "$credential_dir/db-password"; then
    IFS= read -rsp 'Contraseña de servicedesk_app: ' password
    printf '\n'
    if [[ -z "$password" ]]; then
        printf 'La contraseña está vacía.\n' >&2
        exit 1
    fi
    printf '%s' "$password" | sudo install -m 600 /dev/stdin "$credential_dir/db-password"
    unset password
fi

if ! systemctl is-active --quiet "$unit" && [[ -n "$(ss -H -ltn 'sport = :8000')" ]]; then
    printf 'El puerto 8000 está ocupado. Detén el servidor manual y repite la instalación.\n' >&2
    exit 1
fi

sudo systemctl daemon-reload
sudo systemctl enable "$unit"
sudo systemctl restart "$unit"

for attempt in {1..30}; do
    if curl --fail --silent --max-time 2 http://127.0.0.1:8000/api/incidents >/dev/null; then
        systemctl is-enabled "$unit"
        systemctl is-active "$unit"
        exit 0
    fi
    sleep 0.2
done
sudo systemctl status "$unit" --no-pager
exit 1
