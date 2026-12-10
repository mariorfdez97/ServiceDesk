#!/usr/bin/env python3
"""Mide una ruta de lectura por HTTPS en la propia VM."""

import concurrent.futures
import http.client
import json
import math
import ssl
import statistics
import time
from urllib.parse import urlencode
from urllib.request import urlopen

CERT = "/etc/ssl/certs/servicedesk.crt"
PATH = "/api/incidents/3"
PROMETHEUS = "http://127.0.0.1:9090/api/v1/query_range"
CONCURRENCY = (1, 4, 12, 24, 40)
SECONDS = 30


def cpu():
    with open("/proc/stat", encoding="ascii") as stream:
        ticks = [int(value) for value in stream.readline().split()[1:9]]
    return sum(ticks), ticks[3] + ticks[4]


def memory():
    with open("/proc/meminfo", encoding="ascii") as stream:
        return int(next(line.split()[1] for line in stream if line.startswith("MemAvailable:"))) / 1024


def request(start, deadline):
    results = []
    connection = http.client.HTTPSConnection("127.0.0.1", context=ssl.create_default_context(cafile=CERT), timeout=3)
    while time.monotonic() < start:
        time.sleep(0.01)
    try:
        while time.monotonic() < deadline:
            t = time.monotonic()
            try:
                connection.request("GET", PATH)
                response = connection.getresponse()
                response.read()
                code = response.status
            except (OSError, http.client.HTTPException):
                connection.close()
                code = 0
            results.append((code, (time.monotonic() - t) * 1000))
    finally:
        connection.close()
    return results


def samples(expr, start, end):
    query = urlencode({"query": expr, "start": start, "end": end, "step": "15s"})
    with urlopen(f"{PROMETHEUS}?{query}", timeout=5) as reply:
        data = json.load(reply)
    return [[timestamp, float(value)] for series in data["data"]["result"]
            for timestamp, value in series["values"] if value not in ("NaN", "+Inf", "-Inf")]


def stage(workers):
    start_wall = time.time() + 1
    start = time.monotonic() + 1
    deadline = start + SECONDS
    before_cpu = cpu()
    available = [memory()]
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        pending = [pool.submit(request, start, deadline) for _ in range(workers)]
        while time.monotonic() < deadline:
            time.sleep(1)
            available.append(memory())
        results = [item for future in pending for item in future.result()]
    after_cpu = cpu()
    elapsed = time.time() - start_wall
    latencies = sorted(duration for _, duration in results)
    counts = {code: sum(status == code for status, _ in results) for code in sorted({status for status, _ in results})}
    print(json.dumps({
        "concurrency": workers, "start": start_wall, "end": start_wall + elapsed,
        "requests": len(results), "status_codes": counts,
        "requests_per_second": round(len(results) / elapsed, 2),
        "mean_ms": round(statistics.mean(latencies), 2),
        "p95_ms": round(latencies[math.ceil(0.95 * len(latencies)) - 1], 2),
        "errors": len(results) - counts.get(200, 0),
        "cpu_percent": round(100 * (1 - (after_cpu[1] - before_cpu[1]) / (after_cpu[0] - before_cpu[0])), 2),
        "memory_available_min_mib": round(min(available), 2),
        "prometheus": {
            "cpu_percent": samples('100 * (1-avg(rate(node_cpu_seconds_total{job="node",mode="idle"}[1m])))', start_wall, start_wall + elapsed),
            "memory_available_mib": samples('node_memory_MemAvailable_bytes{job="node"}/1048576', start_wall, start_wall + elapsed),
            "requests_per_second": samples('sum(rate(servicedesk_http_requests_total{job="servicedesk",route="/api/incidents/{incident_id}"}[1m]))', start_wall, start_wall + elapsed),
        },
    }, ensure_ascii=False), flush=True)
    return len(results), len(results) - counts.get(200, 0), min(available)


for concurrency in CONCURRENCY:
    total, errors, remaining = stage(concurrency)
    if errors / total > 0.02 or remaining < 120:
        break
    time.sleep(6)
