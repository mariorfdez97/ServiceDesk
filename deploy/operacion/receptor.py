#!/usr/bin/env python3
"""Receptor local de Alertmanager con una vista de lectura para el móvil."""

import html
import json
import os
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock

STATE = Path(os.environ["STATE_DIRECTORY"])
EVENTS = STATE / "notificaciones.jsonl"
LOCK = Lock()


class Receiver(BaseHTTPRequestHandler):
    def reply(self, body, content_type, status=200):
        body = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path != "/webhook":
            self.send_error(404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 1_048_576:
                raise ValueError
            payload = json.loads(self.rfile.read(length))
            if payload["status"] not in ("firing", "resolved") or not isinstance(payload["alerts"], list):
                raise ValueError
        except (ValueError, KeyError, TypeError):
            self.send_error(400)
            return
        record = {"receivedAt": datetime.now(timezone.utc).isoformat(), "notification": payload}
        with LOCK:
            if EVENTS.exists() and EVENTS.stat().st_size >= 2 * 1024 * 1024:
                EVENTS.replace(STATE / "notificaciones-anteriores.jsonl")
            with EVENTS.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(record, ensure_ascii=False) + "\n")
        self.reply('{"received":true}', "application/json")

    def do_GET(self):
        if self.path not in ("/", "/events", "/manifest.webmanifest", "/app.js", "/sw.js", "/icon.svg"):
            self.send_error(404)
            return
        if self.path == "/manifest.webmanifest":
            manifest = {
                "name": "Alertas de ServiceDesk", "short_name": "ServiceDesk",
                "start_url": "/operacion/", "scope": "/operacion/", "display": "standalone",
                "icons": [{"src": "icon.svg", "sizes": "any", "type": "image/svg+xml"}],
            }
            self.reply(json.dumps(manifest), "application/manifest+json")
            return
        if self.path == "/icon.svg":
            self.reply(ICON, "image/svg+xml")
            return
        if self.path == "/app.js":
            self.reply(SCRIPT, "text/javascript; charset=utf-8")
            return
        if self.path == "/sw.js":
            self.reply(WORKER, "text/javascript; charset=utf-8")
            return
        with LOCK:
            lines = EVENTS.read_text(encoding="utf-8").splitlines()[-30:] if EVENTS.exists() else []
        events = [json.loads(line) for line in reversed(lines)]
        if self.path == "/events":
            self.reply(json.dumps(events, ensure_ascii=False), "application/json")
            return
        cards = []
        for event in events:
            notice = event["notification"]
            status = "Resuelta" if notice["status"] == "resolved" else "Activa"
            for alert in notice["alerts"]:
                title = html.escape(alert["labels"].get("alertname", "ServiceDesk"))
                timestamp = html.escape(event["receivedAt"])
                summary = html.escape(alert.get("annotations", {}).get("summary", ""))
                cards.append(f"<article><strong>{title}</strong><p>{status} · {summary}</p><time>{timestamp}</time></article>")
        self.reply(PAGE.replace("{{events}}", "".join(cards) or "<p>Todavía no hay alertas.</p>"), "text/html; charset=utf-8")


ICON = """<svg xmlns="http://www.w3.org/2000/svg" width="216" height="216" viewBox="0 0 216 216">
<rect width="216" height="216" rx="40" fill="#163345"/>
<path d="M108 43 177 170H39Z" fill="#fff"/><path d="M108 86v40" stroke="#163345" stroke-width="12"/>
<circle cx="108" cy="145" r="6" fill="#163345"/></svg>"""

PAGE = """<!doctype html><html lang="es"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="manifest" href="manifest.webmanifest"><title>Alertas de ServiceDesk</title>
<style>
body{margin:0 auto;padding:1.4rem;max-width:42rem;background:#f2f6f7;color:#163345;font:1rem/1.55 system-ui}
article{background:white;border:1px solid #cad7dd;border-radius:.65rem;margin:.75rem 0;padding:1rem}
p{margin:.4rem 0} time{color:#405966}button{padding:.55rem .8rem;font:inherit}
</style>
<h1>Alertas de ServiceDesk</h1><p>Notificaciones recientes de Alertmanager.</p>
<button id="notify" type="button" hidden>Activar avisos mientras esta vista esté abierta</button>
<main>{{events}}</main><script src="app.js" defer></script></html>"""

SCRIPT = """const button = document.querySelector('#notify');
const worker = 'serviceWorker' in navigator ? navigator.serviceWorker.register('sw.js') : Promise.resolve(null);
if ('Notification' in window && 'serviceWorker' in navigator) {
  button.hidden = false;
  button.addEventListener('click', async () => {
    const permission = await Notification.requestPermission();
    button.textContent = permission === 'granted' ? 'Avisos activos en esta vista' : 'Avisos sin permiso';
  });
}
let last;
async function poll() {
  try {
    const response = await fetch('events');
    if (!response.ok) return;
    const [item] = await response.json();
    if (item && last && item.receivedAt !== last && 'Notification' in window
        && Notification.permission === 'granted') {
      try {
        const registration = await worker;
        if (registration) await registration.showNotification('ServiceDesk · ' + item.notification.status, {
          body: item.notification.alerts[0]?.labels.alertname ?? 'Nueva alerta', icon: 'icon.svg'
        });
      } catch {
        // Algunos navegadores móviles solo ofrecen avisos con push en segundo plano.
        document.querySelector('h1').textContent = 'Alertas de ServiceDesk · aviso nuevo';
      }
    }
    if (item) last = item.receivedAt;
  } catch {
    // El siguiente ciclo vuelve a consultar el receptor.
  }
}
poll();
setInterval(poll, 15000);"""

WORKER = """self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  event.waitUntil(self.clients.openWindow('/operacion/'));
});
"""

if __name__ == "__main__":
    host = os.environ.get("SERVICEDESK_WEBHOOK_BIND", "127.0.0.1")
    ThreadingHTTPServer((host, 9080), Receiver).serve_forever()
