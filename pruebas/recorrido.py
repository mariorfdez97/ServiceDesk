"""Prueba las operaciones de una incidencia temporal en el servidor local."""

import argparse
import json
import ssl
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def peticion(metodo, ruta, codigo, datos=None):
    cuerpo = json.dumps(datos).encode("utf-8") if datos is not None else None
    solicitud = Request(servidor + ruta, data=cuerpo, method=metodo)
    if cuerpo is not None:
        solicitud.add_header("Content-Type", "application/json")

    try:
        respuesta = urlopen(solicitud, context=contexto, timeout=8)
    except HTTPError as error:
        # Una respuesta 404 o 422 puede ser precisamente la que se está probando.
        respuesta = error

    with respuesta:
        print(metodo, ruta, respuesta.status)
        if respuesta.status != codigo:
            raise RuntimeError(f"{metodo} {ruta} devolvió {respuesta.status}. Se esperaba {codigo}.")
        if codigo != 204:
            return json.load(respuesta)


def comprobar():
    ping = peticion("GET", "/api/ping", 200)
    if ping.get("status") != "ok":
        raise RuntimeError("La API no ha confirmado que esté activa")

    salud = peticion("GET", "/health", 200)
    if salud.get("status") != "ok" or salud.get("database") != "ok":
        raise RuntimeError("La API no ha confirmado el acceso a PostgreSQL")

    autores = peticion("GET", "/api/users", 200)
    if not autores:
        raise RuntimeError("La prueba necesita un autor en la tabla users")

    datos = {
        "title": "Prueba de conexión",
        "description": "Comprobar el cambio de estado y los comentarios",
        "priority": "low",
    }
    nueva = peticion("POST", "/api/incidents", 201, datos)
    ruta = f"/api/incidents/{nueva['id']}"
    try:
        if nueva["status"] != "open":
            raise RuntimeError("La incidencia debería empezar abierta")
        if peticion("GET", ruta + "/comments", 200) != []:
            raise RuntimeError("La incidencia nueva ya tiene comentarios")
        listado = peticion("GET", "/api/incidents", 200)
        if nueva["id"] not in [fila["id"] for fila in listado]:
            raise RuntimeError("La incidencia creada no aparece en el listado")

        datos["status"] = "in_progress"
        peticion("PUT", ruta, 200, datos)
        guardada = peticion("GET", ruta, 200)
        if guardada["status"] != datos["status"]:
            raise RuntimeError("No se guardó el nuevo estado")

        cambio_invalido = dict(datos, status="desconocido")
        peticion("PUT", ruta, 422, cambio_invalido)
        if peticion("GET", ruta, 200) != guardada:
            raise RuntimeError("El cambio rechazado ha modificado la incidencia")

        comentario = {"user_id": autores[0]["id"], "comment": "Cambio comprobado"}
        vacio = {"user_id": autores[0]["id"], "comment": "   "}
        peticion("POST", ruta + "/comments", 422, vacio)
        creado = peticion("POST", ruta + "/comments", 201, comentario)
        lista = peticion("GET", ruta + "/comments", 200)
        if lista != [creado] or creado["comment"] != comentario["comment"]:
            raise RuntimeError("Los comentarios recuperados no coinciden con el que se guardó")
        if creado["user_id"] != comentario["user_id"] or creado["incident_id"] != nueva["id"]:
            raise RuntimeError("El autor o la incidencia del comentario son incorrectos")
    finally:
        peticion("DELETE", ruta, 204)

    peticion("GET", ruta, 404)
    peticion("GET", ruta + "/comments", 404)


if __name__ == "__main__":
    opciones = argparse.ArgumentParser(description=__doc__)
    opciones.add_argument("--compose", action="store_true", help="Usar el HTTPS local de Compose")
    servidor = "http://127.0.0.1:8000"
    contexto = None
    if opciones.parse_args().compose:
        servidor = "https://127.0.0.1:8443"
        raiz = Path(__file__).resolve().parents[1]
        certificado = raiz / "deploy/contenedores/tls/servicedesk.crt"
        if not certificado.is_file():
            raise SystemExit("Falta tls/servicedesk.crt. Comprueba el primer arranque de Compose.")
        contexto = ssl.create_default_context(cafile=certificado)

    try:
        comprobar()
    except (URLError, TimeoutError) as error:
        raise SystemExit(f"No se pudo conectar con {servidor}. {error}") from None
    except RuntimeError as error:
        raise SystemExit(str(error)) from None
    print("Estado y comentario verificados. Incidencia de prueba eliminada.")
