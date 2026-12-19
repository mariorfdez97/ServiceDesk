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


if __name__ == "__main__":
    opciones = argparse.ArgumentParser(description=__doc__)
    opciones.add_argument("carpeta", type=Path, help="Directorio de evidencias de la parte 2")
    carpeta = opciones.parse_args().carpeta
    try:
        comprobar_carga(carpeta / "fase-09/carga.jsonl")
    except (OSError, ValueError, KeyError) as error:
        raise SystemExit(f"No se han podido verificar los datos. {error}") from None
