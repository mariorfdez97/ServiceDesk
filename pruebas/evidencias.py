"""Revisa los registros del ensayo sin enviar peticiones a la máquina."""

import argparse
import json
from pathlib import Path


def comprobar_carga(fichero):
    total = 0
    errores = 0
    with fichero.open(encoding="utf-8") as datos:
        for linea in datos:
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
    print(f"Carga: {total} peticiones, {total - errores} con HTTP 200 y {errores} fallidas.")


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


if __name__ == "__main__":
    opciones = argparse.ArgumentParser(description=__doc__)
    opciones.add_argument("carpeta", type=Path, help="Directorio de evidencias de la parte 2")
    carpeta = opciones.parse_args().carpeta
    try:
        comprobar_carga(carpeta / "fase-09/carga.jsonl")
        comprobar_restauracion(carpeta / "fase-12")
    except (OSError, ValueError, KeyError) as error:
        raise SystemExit(f"No se han podido verificar los datos. {error}") from None
