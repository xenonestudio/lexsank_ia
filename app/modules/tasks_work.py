# LexSank - lexsank@lexsank.xyz - http://lexsank.xyz
# Creado: 2026-12-28 | Editado: 2026-12-28
"""Módulo 1: Gestión del Día a Día, Tareas, Instalaciones e Incidentes."""

from __future__ import annotations

import json
import uuid
from typing import Any, Literal

from fastapi import APIRouter, Header, HTTPException, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field

from app.storage.db import SQLiteStore, utc_now_iso
from app.storage.schemas import ApiEnvelope, PageMeta, VisibilityScope

TaskCategory = Literal["hogar", "trabajo", "amistades", "conocidos", "otros"]
EventType = Literal["especial", "canonico", "cotidiano"]
Difficulty = Literal["facil", "dificil", "complicado", "incompleto"]
TaskStatus = Literal["pending", "in_progress", "done", "cancelled"]
SourceNode = Literal["local", "colab", "cpanel", "mobile"]

router = APIRouter(prefix="/api/v1/tasks", tags=["M1 - Tasks & Work"])


class TaskCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=2, max_length=160)
    category: TaskCategory = "trabajo"
    event_type: EventType = "cotidiano"
    difficulty: Difficulty = "facil"
    duration_min: int = Field(default=0, ge=0, le=10080)
    status: TaskStatus = "pending"
    is_incident: bool = False
    incident_notes: str | None = Field(default=None, max_length=1000)
    execution_correct: bool | None = None
    visibility_scope: VisibilityScope = "private"
    source_node: SourceNode = "local"


class TaskUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=2, max_length=160)
    category: TaskCategory | None = None
    event_type: EventType | None = None
    difficulty: Difficulty | None = None
    duration_min: int | None = Field(default=None, ge=0, le=10080)
    status: TaskStatus | None = None
    is_incident: bool | None = None
    incident_notes: str | None = Field(default=None, max_length=1000)
    execution_correct: bool | None = None


class TaskOut(BaseModel):
    id: str
    title: str
    category: TaskCategory
    event_type: EventType
    difficulty: Difficulty
    duration_min: int
    status: TaskStatus
    is_incident: bool
    incident_notes: str | None
    execution_correct: bool | None
    visibility_scope: VisibilityScope
    source_node: SourceNode
    created_at: str
    updated_at: str


def _row_to_task(row: Any) -> TaskOut:
    exec_ok = row["execution_correct"]
    return TaskOut(
        id=str(row["id"]),
        title=str(row["title"]),
        category=row["category"],
        event_type=row["event_type"],
        difficulty=row["difficulty"],
        duration_min=int(row["duration_min"]),
        status=row["status"],
        is_incident=bool(row["is_incident"]),
        incident_notes=str(row["incident_notes"]) if row["incident_notes"] is not None else None,
        execution_correct=bool(exec_ok) if exec_ok is not None else None,
        visibility_scope=row["visibility_scope"],
        source_node=row["source_node"],
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


@router.post("", response_model=ApiEnvelope[TaskOut], status_code=status.HTTP_201_CREATED)
def create_task(
    payload: TaskCreate,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> ApiEnvelope[TaskOut]:
    store: SQLiteStore = request.app.state.store
    if idempotency_key:
        cached = store.get_idempotency(idempotency_key.strip(), "m1_create_task")
        if cached is not None:
            return ApiEnvelope(ok=True, data=TaskOut.model_validate_json(cached))

    now = utc_now_iso()
    task_id = str(uuid.uuid4())
    clean_title = payload.title.strip().replace("\x00", "")
    clean_notes = payload.incident_notes.strip().replace("\x00", "") if payload.incident_notes else None
    exec_val = None if payload.execution_correct is None else int(payload.execution_correct)

    with store.connection() as conn:
        conn.execute(
            """
            INSERT INTO tasks_work (
                id, title, category, event_type, difficulty, duration_min, status,
                is_incident, incident_notes, execution_correct, visibility_scope,
                source_node, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                task_id,
                clean_title,
                payload.category,
                payload.event_type,
                payload.difficulty,
                payload.duration_min,
                payload.status,
                int(payload.is_incident),
                clean_notes,
                exec_val,
                payload.visibility_scope,
                payload.source_node,
                now,
                now,
            ),
        )
        row = conn.execute("SELECT * FROM tasks_work WHERE id = ?;", (task_id,)).fetchone()

    out = _row_to_task(row)
    if idempotency_key:
        store.save_idempotency(idempotency_key.strip(), "m1_create_task", out.model_dump_json())
    return ApiEnvelope(ok=True, data=out)


@router.get("", response_model=ApiEnvelope[list[TaskOut]])
def list_tasks(
    request: Request,
    task_status: TaskStatus | None = Query(default=None, alias="status"),
    category: TaskCategory | None = Query(default=None),
    is_incident: bool | None = Query(default=None),
    visibility_scope: VisibilityScope = Query(default="private"),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
) -> ApiEnvelope[list[TaskOut]]:
    store: SQLiteStore = request.app.state.store
    clauses = ["visibility_scope = ?"]
    params: list[Any] = [visibility_scope]
    if task_status is not None:
        clauses.append("status = ?")
        params.append(task_status)
    if category is not None:
        clauses.append("category = ?")
        params.append(category)
    if is_incident is not None:
        clauses.append("is_incident = ?")
        params.append(int(is_incident))

    where_sql = " AND ".join(clauses)
    offset = (page - 1) * limit
    with store.connection() as conn:
        total = int(conn.execute(f"SELECT COUNT(*) FROM tasks_work WHERE {where_sql};", params).fetchone()[0])
        rows = conn.execute(
            f"SELECT * FROM tasks_work WHERE {where_sql} ORDER BY created_at DESC LIMIT ? OFFSET ?;",
            [*params, limit, offset],
        ).fetchall()

    items = [_row_to_task(r) for r in rows]
    return ApiEnvelope(
        ok=True,
        data=items,
        meta=PageMeta(page=page, limit=limit, total=total, hasMore=(offset + len(items)) < total),
    )


@router.patch("/{task_id}", response_model=ApiEnvelope[TaskOut])
def update_task(task_id: str, payload: TaskUpdate, request: Request) -> ApiEnvelope[TaskOut]:
    store: SQLiteStore = request.app.state.store
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Sin campos para actualizar.")

    allowed_cols = {
        "title", "category", "event_type", "difficulty", "duration_min",
        "status", "is_incident", "incident_notes", "execution_correct",
    }
    sets: list[str] = []
    params: list[Any] = []
    for key, val in updates.items():
        if key not in allowed_cols:
            continue
        if key in ("is_incident", "execution_correct") and val is not None:
            val = int(bool(val))
        if isinstance(val, str):
            val = val.strip().replace("\x00", "")
        sets.append(f"{key} = ?")
        params.append(val)

    sets.append("updated_at = ?")
    params.append(utc_now_iso())
    params.append(task_id)

    with store.connection() as conn:
        cur = conn.execute(f"UPDATE tasks_work SET {', '.join(sets)} WHERE id = ?;", params)
        if cur.rowcount == 0:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tarea no encontrada.")
        row = conn.execute("SELECT * FROM tasks_work WHERE id = ?;", (task_id,)).fetchone()
    return ApiEnvelope(ok=True, data=_row_to_task(row))


@router.delete("/{task_id}", response_model=ApiEnvelope[dict[str, Any]])
def delete_task(task_id: str, request: Request) -> ApiEnvelope[dict[str, Any]]:
    store: SQLiteStore = request.app.state.store
    with store.connection() as conn:
        cur = conn.execute("DELETE FROM tasks_work WHERE id = ?;", (task_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tarea no encontrada.")
    return ApiEnvelope(ok=True, data={"id": task_id, "deleted": True})
