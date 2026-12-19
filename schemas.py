from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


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
