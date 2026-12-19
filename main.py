from pathlib import Path as FilePath
from typing import Annotated

import psycopg
from fastapi import FastAPI, HTTPException, Path, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from db import connect_db
from metrics import setup_metrics
from schemas import (
    ApiError, CommentCreate, CommentResponse, HealthResponse,
    IncidentCreate, IncidentResponse, IncidentUpdate, PingResponse, UserResponse,
)


app = FastAPI(
    title="ServiceDesk",
    description="API REST para gestionar incidencias y sus comentarios.",
)
setup_metrics(app)

INCIDENTS_TAG = "Incidencias"
COMMENTS_TAG = "Comentarios"
INCIDENT_NOT_FOUND = {404: {"model": ApiError, "description": "Incidencia no encontrada"}}


@app.get(
    "/health",
    response_model=HealthResponse,
    responses={503: {"model": HealthResponse, "description": "PostgreSQL no disponible"}},
    summary="Comprobar el estado de la API y de PostgreSQL",
)
def health(response: Response) -> HealthResponse:
    response.headers["Cache-Control"] = "no-store"
    try:
        with connect_db() as conn:
            conn.execute("SELECT 1").fetchone()
    except psycopg.Error:
        response.status_code = 503
        return HealthResponse(status="degraded", database="unavailable")

    return HealthResponse(status="ok", database="ok")


@app.get("/api/ping", response_model=PingResponse, summary="Comprobar que la API responde")
def ping():
    return {"status": "ok"}


@app.get(
    "/api/incidents", tags=[INCIDENTS_TAG], response_model=list[IncidentResponse],
    summary="Listar incidencias",
)
def list_incidents():
    with connect_db() as conn:
        return conn.execute(
            """
            SELECT id, title, description, priority, status, created_at, updated_at
            FROM incidents
            ORDER BY id DESC
            """
        ).fetchall()


@app.post(
    "/api/incidents", tags=[INCIDENTS_TAG], response_model=IncidentResponse,
    status_code=201, summary="Crear una incidencia",
)
def create_incident(incident: IncidentCreate):
    with connect_db() as conn:
        return conn.execute(
            """
            INSERT INTO incidents (title, description, priority)
            VALUES (%s, %s, %s)
            RETURNING id, title, description, priority, status, created_at, updated_at
            """,
            (incident.title, incident.description, incident.priority),
        ).fetchone()


@app.get(
    "/api/incidents/{incident_id}", tags=[INCIDENTS_TAG], response_model=IncidentResponse,
    responses=INCIDENT_NOT_FOUND, summary="Consultar una incidencia",
)
def get_incident(incident_id: int):
    with connect_db() as conn:
        incident = conn.execute(
            """
            SELECT id, title, description, priority, status, created_at, updated_at
            FROM incidents
            WHERE id = %s
            """,
            (incident_id,),
        ).fetchone()

    if incident is None:
        raise HTTPException(status_code=404, detail="Incidencia no encontrada")

    return incident


@app.put(
    "/api/incidents/{incident_id}", tags=[INCIDENTS_TAG], response_model=IncidentResponse,
    responses=INCIDENT_NOT_FOUND, summary="Actualizar una incidencia",
)
def update_incident(incident_id: int, incident: IncidentUpdate):
    with connect_db() as conn:
        updated = conn.execute(
            """
            UPDATE incidents
            SET title = %s,
                description = %s,
                priority = %s,
                status = %s,
                updated_at = now()
            WHERE id = %s
            RETURNING id, title, description, priority, status, created_at, updated_at
            """,
            (
                incident.title,
                incident.description,
                incident.priority,
                incident.status,
                incident_id,
            ),
        ).fetchone()

    if updated is None:
        raise HTTPException(status_code=404, detail="Incidencia no encontrada")

    return updated


@app.delete(
    "/api/incidents/{incident_id}", tags=[INCIDENTS_TAG], status_code=204,
    responses=INCIDENT_NOT_FOUND, summary="Eliminar una incidencia",
)
def delete_incident(incident_id: int) -> Response:
    with connect_db() as conn:
        deleted = conn.execute(
            "DELETE FROM incidents WHERE id = %s RETURNING id",
            (incident_id,),
        ).fetchone()

    if deleted is None:
        raise HTTPException(status_code=404, detail="Incidencia no encontrada")

    return Response(status_code=204)


@app.get(
    "/api/incidents/{incident_id}/comments",
    tags=[COMMENTS_TAG],
    response_model=list[CommentResponse],
    responses=INCIDENT_NOT_FOUND, summary="Listar los comentarios de una incidencia",
)
def list_comments(incident_id: Annotated[int, Path(gt=0, le=2**63 - 1)]):
    with connect_db() as conn:
        rows = conn.execute(
            """
            SELECT c.id, c.incident_id, c.user_id, c.comment, c.created_at
            FROM incidents AS i
            LEFT JOIN comments AS c ON c.incident_id = i.id
            WHERE i.id = %s
            ORDER BY c.id
            """,
            (incident_id,),
        ).fetchall()

    if not rows:
        raise HTTPException(status_code=404, detail="Incidencia no encontrada")

    # El LEFT JOIN conserva la incidencia aunque todavía no tenga comentarios.
    if rows[0]["id"] is None:
        return []
    return rows


@app.post(
    "/api/incidents/{incident_id}/comments",
    tags=[COMMENTS_TAG],
    response_model=CommentResponse,
    status_code=201,
    responses={404: {"model": ApiError, "description": "Incidencia o usuario no encontrado"}},
    summary="Añadir un comentario",
)
def create_comment(
    incident_id: Annotated[int, Path(gt=0, le=2**63 - 1)], comment: CommentCreate
):
    try:
        with connect_db() as conn:
            return conn.execute(
                """
                INSERT INTO comments (incident_id, user_id, comment)
                VALUES (%s, %s, %s)
                RETURNING id, incident_id, user_id, comment, created_at
                """,
                (incident_id, comment.user_id, comment.comment),
            ).fetchone()
    except psycopg.errors.ForeignKeyViolation as exc:
        if exc.diag.constraint_name == "comments_incident_id_fkey":
            raise HTTPException(status_code=404, detail="Incidencia no encontrada") from exc
        if exc.diag.constraint_name == "comments_user_id_fkey":
            raise HTTPException(status_code=404, detail="Usuario no encontrado") from exc
        raise


WEB_DIR = FilePath(__file__).resolve().parent / "web"
app.mount("/assets", StaticFiles(directory=WEB_DIR / "assets"), name="web-assets")


@app.get("/", include_in_schema=False)
def web_interface():
    return FileResponse(WEB_DIR / "index.html")


@app.get("/api/users", tags=[COMMENTS_TAG], response_model=list[UserResponse], summary="Listar autores")
def list_users():
    with connect_db() as conn:
        return conn.execute("SELECT id, name FROM users ORDER BY name, id").fetchall()
