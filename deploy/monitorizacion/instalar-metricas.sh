#!/usr/bin/env bash
set -euo pipefail

dir=$(cd -- "$(dirname -- "$0")" && pwd)

promtool check config "$dir/prometheus.yml"
bash "$dir/../instalar-systemd.sh"
sudo install -m 644 "$dir/prometheus.yml" /etc/prometheus/prometheus.yml
sudo systemctl reload prometheus
