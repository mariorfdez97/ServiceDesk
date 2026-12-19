#!/usr/bin/env bash
# Prueba el diagnóstico con respuestas de ejemplo, sin reiniciar servicios.
set -euo pipefail

script=$(dirname "$0")/../deploy/operacion/verificar-arranque
dir=$(mktemp -d)
trap 'rm -f -- "$dir/boot-antes.txt" "$dir/salida"; rmdir -- "$dir"' EXIT
command -v jq >/dev/null

systemctl() { echo active; }
pg_isready() { echo "PostgreSQL de prueba"; }
sleep() { :; }
curl() {
    case "$*" in
        */api/health) echo "$grafana" ;;
        */health) echo "$salud" ;;
        */targets) echo "$destinos" ;;
        */-/ready) printf 'OK' ;;
        */events) echo "$eventos" ;;
        *) return 1 ;;
    esac
}
export -f systemctl pg_isready sleep curl

export salud='{"status":"ok","database":"ok"}'
export grafana='{"database":"ok","version":"prueba"}'
export eventos='[]'
export destinos='{"data":{"activeTargets":[
    {"labels":{"job":"prometheus"},"health":"up"},
    {"labels":{"job":"node"},"health":"up"},
    {"labels":{"job":"servicedesk"},"health":"up"},
    {"labels":{"job":"servicedesk-health"},"health":"up"}
]}}'

debe_fallar() {
    if bash "$script" "$dir" > "$dir/salida" 2>&1; then
        echo "Se aceptó por error el caso de prueba: $1" >&2
        exit 1
    fi
    echo "Detectado: $1"
}

debe_fallar "falta el identificador de arranque"
cat /proc/sys/kernel/random/boot_id > "$dir/boot-antes.txt"
debe_fallar "sigue el mismo arranque"

echo '00000000-0000-0000-0000-000000000000' > "$dir/boot-antes.txt"
bash "$script" "$dir" > "$dir/salida"
grep -Fxq 'Alertmanager: OK' "$dir/salida"
grep -Fxq 'Eventos conservados en el receptor: 0' "$dir/salida"
echo "Aceptados los cuatro destinos y la lista vacía de avisos."

salud='{"status":"degraded","database":"unavailable"}' debe_fallar "base de datos inaccesible"
grafana='{"database":"error"}' debe_fallar "Grafana sin base de datos"
eventos='{"error":"sin datos"}' debe_fallar "respuesta de avisos incorrecta"
destinos=${destinos/servicedesk-health/otro} debe_fallar "falta la sonda aunque hay cuatro destinos"
