import os
from datetime import datetime
from pathlib import Path as FilePath
from time import perf_counter
from typing import Annotated, Literal

import psycopg
from fastapi import FastAPI, HTTPException, Path, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from psycopg.rows import dict_row
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

app = FastAPI(
    title="ServiceDesk",
    description="API REST para gestionar incidencias y sus comentarios.",
)


API_METHODS = {"GET", "HEAD", "OPTIONS", "POST", "PUT", "DELETE"}
REQUESTS = Counter(
    "servicedesk_http_requests_total",
    "Peticiones de la API por método, ruta y código HTTP.",
    ("method", "route", "status"),
)
DURATION = Histogram(
    "servicedesk_http_request_duration_seconds",
    "Tiempo de respuesta de la API en segundos.",
    ("method", "route"),
)
RUNNING = Gauge("servicedesk_api_running", "El proceso de FastAPI está respondiendo.")
RUNNING.set(1)


@app.middleware("http")
async def measure_requests(request: Request, call_next):
    if not request.url.path.startswith("/api/"):
        return await call_next(request)

    start = perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        method = request.method
        if method not in API_METHODS:
            method = "OTHER"

        # Agrupar por ruta evita crear una serie de métricas por cada ID.
        route = "unmatched"
        if request.scope.get("route") is not None:
            route = request.scope["route"].path
        REQUESTS.labels(method, route, str(status)).inc()
        DURATION.labels(method, route).observe(perf_counter() - start)


@app.get("/metrics", include_in_schema=False)
def metrics():
    return Response(generate_latest(), headers={"Content-Type": CONTENT_TYPE_LATEST})


INCIDENTS_TAG = "Incidencias"
COMMENTS_TAG = "Comentarios"


class PingResponse(BaseModel):
    status: Literal["ok"]


class ApiError(BaseModel):
    detail: str


class IncidentResponse(BaseModel):
    id: int
    title: str
    description: str
    priority: Literal["low", "medium", "high"]
    status: Literal["open", "in_progress", "closed"]
    created_at: datetime
    updated_at: datetime


class CommentResponse(BaseModel):
    id: int
    incident_id: int
    user_id: int
    comment: str
    created_at: datetime


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    database: Literal["ok", "unavailable"]


class IncidentCreate(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "title": "Impresora sin conexión",
                    "description": "La impresora de la oficina no responde",
                    "priority": "medium",
                }
            ]
        }
    )

    title: str = Field(min_length=1)
    description: str = Field(min_length=1)
    priority: Literal["low", "medium", "high"]


class IncidentUpdate(IncidentCreate):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "title": "Impresora sin conexión",
                    "description": "La impresora de la oficina no responde",
                    "priority": "medium",
                    "status": "in_progress",
                }
            ]
        }
    )

    status: Literal["open", "in_progress", "closed"]


class CommentCreate(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "user_id": 1,
                    "comment": "He revisado la conexión.",
                }
            ]
        }
    )

    user_id: int = Field(gt=0, le=2**63 - 1)
    comment: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class UserResponse(BaseModel):
    id: int
    name: str


INCIDENT_NOT_FOUND = {404: {"model": ApiError, "description": "Incidencia no encontrada"}}


def database_password():
    credentials = os.environ.get("CREDENTIALS_DIRECTORY")
    if credentials:
        return (FilePath(credentials) / "db-password").read_text(encoding="utf-8")
    return os.environ["SERVICEDESK_DB_PASSWORD"]


def connect_db():
    return psycopg.connect(
        host=os.getenv("SERVICEDESK_DB_HOST", "127.0.0.1"),
        dbname=os.getenv("SERVICEDESK_DB_NAME", "servicedesk"),
        user="servicedesk_app",
        password=database_password(),
        connect_timeout=5,
        row_factory=dict_row,
    )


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
