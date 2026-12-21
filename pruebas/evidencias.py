"""Revisa los registros del ensayo sin enviar peticiones a la máquina."""

import argparse
import json
from datetime import datetime
from pathlib import Path


def comprobar_carga(fichero):
    total = 0
    errores = 0
    with fichero.open(encoding="utf-8") as datos:
        for linea in datos:
            if not linea.strip():
                continue
            tramo = json.loads(linea)
            codigos = tramo["status_codes"]
            if sum(codigos.values()) != tramo["requests"]:
                raise ValueError("El total no coincide con los códigos de respuesta")
            fallos = tramo["requests"] - codigos.get("200", 0)
            if fallos != tramo["errors"]:
                raise ValueError("El recuento de errores no coincide")
            total += tramo["requests"]
            errores += fallos

    if total == 0:
        raise ValueError("El fichero de carga no contiene peticiones")
    print(f"Carga: {total} peticiones. Respuestas HTTP 200: {total - errores}. Fallos: {errores}.")


def comprobar_restauracion(carpeta):
    def leer(nombre):
        return json.loads((carpeta / nombre).read_text(encoding="utf-8"))

    incidencia = leer("registro-original.json")
    comentario = leer("comentario-original.json")
    if leer("registro-restaurado.json") != incidencia:
        raise ValueError("La incidencia restaurada tiene diferencias")
    if comentario["incident_id"] != incidencia["id"]:
        raise ValueError("El comentario original corresponde a otra incidencia")
    if comentario not in leer("comentario-restaurado.json"):
        raise ValueError("El comentario restaurado tiene diferencias")
    print(f"Restauración: coinciden la incidencia {incidencia['id']} y el comentario {comentario['id']}.")


def comprobar_alertas(carpeta):
    for caso in ("api", "db", "cpu", "disco", "http5xx"):
        datos = json.loads((carpeta / f"{caso}.json").read_text(encoding="utf-8"))
        nombre = datos["prometheus"]["labels"]["alertname"]
        aviso = datos["alertmanager"]
        notificacion = datos["receptor"]["notification"]
        if aviso["labels"]["alertname"] != nombre or notificacion["status"] != "firing":
            raise ValueError(f"{caso}: se esperaba la alerta activa {nombre}")
        for alerta in notificacion["alerts"]:
            if alerta["labels"]["alertname"] == nombre and alerta["fingerprint"] == aviso["fingerprint"]:
                break
        else:
            raise ValueError(f"{caso}: el receptor no tiene el aviso de Alertmanager")
        inicio = datetime.fromisoformat(datos["inicio"])
        recibido = datetime.fromisoformat(datos["receptor"]["receivedAt"])
        demora = (recibido - inicio).total_seconds()
        if demora < 0:
            raise ValueError(f"{caso}: el aviso es anterior al incidente")
        print(f"{nombre}: recibido a los {demora:.2f} s, comprobado a los {datos['entrega_segundos']:.2f} s.")


if __name__ == "__main__":
    opciones = argparse.ArgumentParser(description=__doc__)
    opciones.add_argument("carpeta", type=Path, help="Directorio de evidencias de la parte 2")
    carpeta = opciones.parse_args().carpeta
    try:
        comprobar_carga(carpeta / "fase-09/carga.jsonl")
        comprobar_restauracion(carpeta / "fase-12")
        comprobar_alertas(carpeta / "fase-14")
    except (OSError, ValueError, KeyError) as error:
        raise SystemExit(f"No se han podido verificar los datos. {error}") from None
