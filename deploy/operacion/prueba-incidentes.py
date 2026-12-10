#!/usr/bin/env python3
"""Reproduce fallos controlados y registra su detección y recuperación."""

import argparse
import concurrent.futures
import json
import os
from pathlib import Path
import ssl
import subprocess
import tempfile
import time
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

SSL = ssl.create_default_context(cafile="/etc/ssl/certs/servicedesk.crt")
PROM = "http://127.0.0.1:9090/api/v1"
AM = "http://127.0.0.1:9093/api/v2/alerts"
RECEIVER = "http://127.0.0.1:9080/events"
HEALTH = "https://127.0.0.1/health"
INCIDENT = "https://127.0.0.1/api/incidents/3"


def visit(url):
    try:
        response = urlopen(url, timeout=4, context=SSL)
    except HTTPError as error:
        response = error
    with response:
        return response.status, response.read()


def payload(url):
    status, body = visit(url)
    if status != 200:
        raise RuntimeError(f"HTTP {status}: {url}")
    return json.loads(body)


def wait_for(predicate, seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            result = predicate()
            if result:
                return result
        except (URLError, TimeoutError, ConnectionError):
            pass
        time.sleep(2)
    raise TimeoutError("La condición esperada no apareció dentro del tiempo previsto")


def run(*arguments):
    return subprocess.check_output(arguments, text=True)


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def alert_named(alerts, name):
    return next((entry for entry in alerts
                 if entry["labels"].get("alertname") == name), None)


def sample_alert(name, started, evidence, max_wait):
    firing = wait_for(lambda: alert_named(
        [alert for alert in payload(PROM + "/alerts")["data"]["alerts"]
         if alert["state"] == "firing"], name), max_wait)
    evidence["deteccion_segundos"] = round(time.monotonic() - started, 2)
    evidence["prometheus"] = firing
    evidence["alertmanager"] = wait_for(lambda: alert_named(payload(AM), name), 45)
    current_time = evidence["inicio"]
    evidence["receptor"] = wait_for(lambda: next((
        event for event in payload(RECEIVER)
        if event["receivedAt"] >= current_time
        and event["notification"]["status"] == "firing"
        and alert_named(event["notification"]["alerts"], name)), None), 60)
    evidence["entrega_segundos"] = round(time.monotonic() - started, 2)


def service_failure(service, name, test):
    watchdog = "servicedesk-recuperar-" + test
    watchdog_delay = "250s" if test == "http5xx" else "160s"
    run("systemd-run", "--quiet", f"--on-active={watchdog_delay}", f"--unit={watchdog}",
        "/usr/bin/systemctl", "start", service)
    evidence = {"inicio": timestamp(), "servicio": service}
    started = time.monotonic()
    try:
        run("systemctl", "stop", service)
        for key, url in (("health_durante", HEALTH), ("api_durante", INCIDENT)):
            code, body = visit(url)
            evidence[key] = {"http": code, "respuesta": body.decode()[:500]}
        expected = 502 if test == "api" else 503
        assert evidence["health_durante"]["http"] == expected
        if test == "http5xx":
            codes = []
            for _ in range(65):
                codes.append(visit(INCIDENT)[0])
                time.sleep(1)
            assert all(code == 500 for code in codes)
            evidence["peticiones_500"] = len(codes)
        sample_alert(name, started, evidence, 105)
        evidence["journal"] = run("journalctl", "-u", service, "-n", "12", "--no-pager")
    finally:
        recovery = time.monotonic()
        run("systemctl", "start", service)
        run("systemctl", "stop", watchdog + ".timer")
        wait_for(lambda: visit(HEALTH)[0] == 200 and visit(INCIDENT)[0] == 200, 30)
        evidence["recuperacion_segundos"] = round(time.monotonic() - recovery, 2)
        evidence["health_despues"] = 200
        print(json.dumps(evidence, ensure_ascii=False, indent=2))


def cpu_pressure(destination):
    name = "ServiceDeskHighCPU"
    started = time.monotonic()
    evidence = {"inicio": timestamp(), "procesos": []}
    workers = []
    try:
        for _ in range(os.cpu_count() or 2):
            process = subprocess.Popen(["nice", "-n", "12", "yes"], stdout=subprocess.DEVNULL)
            workers.append(process)
            evidence["procesos"].append(process.pid)
        sample_alert(name, started, evidence, 410)
        evidence["causa"] = run("ps", "-o", "pid,pcpu,ni,comm", "-p", ",".join(str(p.pid) for p in workers))
    finally:
        for worker in workers:
            worker.terminate()
        for worker in workers:
            worker.wait(timeout=10)
        wait_for(lambda: alert_named(payload(PROM + "/alerts")["data"]["alerts"], name) is None, 100)
        evidence["retirada_segundos"] = round(time.monotonic() - started, 2)
        destination.write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")


def disk_pressure(destination):
    name = "ServiceDeskDiskSpaceLow"
    started = time.monotonic()
    mount = Path("/mnt/servicedesk-prueba")
    evidence = {"inicio": timestamp(), "montaje": str(mount)}
    with tempfile.TemporaryDirectory(prefix="sd-disco-", dir="/var/tmp") as name_dir:
        image = Path(name_dir) / "prueba.ext4"
        with image.open("wb") as stream:
            stream.truncate(96 * 1024 * 1024)
        run("mkfs.ext4", "-q", "-F", str(image))
        mount.mkdir()
        mounted = False
        try:
            run("mount", "-o", "loop,nosuid,nodev,noexec", str(image), str(mount))
            mounted = True
            fs = os.statvfs(mount)
            keep = int(fs.f_blocks * fs.f_frsize * 0.10)
            with (mount / "carga").open("wb") as stream:
                os.posix_fallocate(stream.fileno(), 0, fs.f_bavail * fs.f_frsize - keep)
            evidence["causa"] = run("df", "-h", str(mount))
            sample_alert(name, started, evidence, 450)
        finally:
            if mounted:
                (mount / "carga").unlink(missing_ok=True)
                run("umount", str(mount))
            mount.rmdir()
            evidence["montaje_retirado"] = True
            destination.write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")


parser = argparse.ArgumentParser()
parser.add_argument("test", choices=("api", "db", "http5xx", "presion", "disco"))
parser.add_argument("destino", type=Path)
args = parser.parse_args()
if args.test == "api":
    service_failure("servicedesk-api", "ServiceDeskAPIDown", "api")
elif args.test == "db":
    service_failure("postgresql@18-main", "ServiceDeskDatabaseUnavailable", "db")
elif args.test == "http5xx":
    service_failure("postgresql@18-main", "ServiceDeskHighHTTP5xx", "http5xx")
elif args.test == "disco":
    disk_pressure(args.destino / "disco.json")
else:
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        cpu = pool.submit(cpu_pressure, args.destino / "cpu.json")
        disk = pool.submit(disk_pressure, args.destino / "disco.json")
        cpu.result()
        disk.result()
