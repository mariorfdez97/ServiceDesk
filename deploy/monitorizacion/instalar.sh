#!/usr/bin/env bash
set -euo pipefail

dir=$(cd -- "$(dirname -- "$0")" && pwd)

sudo apt install --no-install-recommends prometheus prometheus-node-exporter
promtool check config "$dir/prometheus.yml"

sudo install -m 644 "$dir/prometheus.yml" /etc/prometheus/prometheus.yml
sudo install -m 644 "$dir/prometheus.default" /etc/default/prometheus
sudo install -m 644 "$dir/node-exporter.default" /etc/default/prometheus-node-exporter

sudo systemctl enable prometheus prometheus-node-exporter
sudo systemctl restart prometheus-node-exporter prometheus
systemctl is-active prometheus prometheus-node-exporter
