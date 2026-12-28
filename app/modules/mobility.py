# LexSank - lexsank@lexsank.xyz - http://lexsank.xyz
# Creado: 2026-12-28 | Editado: 2026-12-28
"""Módulo 4: Movilidad, Logística, Prevención de Empalmes y Avisos."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

from fastapi import APIRouter, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field

from app.storage.db import SQLiteStore, utc_now_iso
from app.storage.schemas import ApiEnvelope, PageMeta, VisibilityScope

TransportMode = Literal["moto", "caminata", "taxi", "buseta"]
SourceNode = Literal["local", "colab", "cpanel", "mobile"]

router = APIRouter(prefix="/api/v1/mobility", tags=["M4 - Mobility & Logistics"])


class TripCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    origin: str = Field(min_length=2, max_length=120)
    destination: str = Field(min_length=2, max_length=120)
    transport_mode: TransportMode
    eta_min: int = Field(ge=1, le=720)
    departure_at: str | None = None
    delay_margin_min: int = Field(default=0, ge=0, le=180)
    visibility_scope: VisibilityScope = "private"
    source_node: SourceNode = "local"


class TripOut(BaseModel):
    id: str
    origin: str
    destination: str
    transport_mode: TransportMode
    eta_min: int
    departure_at: str
    arrival_eta_at: str
    delay_margin_min: int
    conflict_detected: bool
    notice_message: str | None
    visibility_scope: VisibilityScope
    source_node: SourceNode
    created_at: str


def _parse_iso(raw: str) -> datetime:
    dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _row_to_trip(r: Any) -> TripOut:
    return TripOut(
        id=str(r["id"]),
        origin=str(r["origin"]),
        destination=str(r["destination"]),
        transport_mode=r["transport_mode"],
        eta_min=int(r["eta_min"]),
        departure_at=str(r["departure_at"]),
        arrival_eta_at=str(r["arrival_eta_at"]),
        delay_margin_min=int(r["delay_margin_min"]),
        conflict_detected=bool(r["conflict_detected"]),
        notice_message=str(r["notice_message"]) if r["notice_message"] is not None else None,
        visibility_scope=r["visibility_scope"],
        source_node=r["source_node"],
        created_at=str(r["created_at"]),
    )


@router.post("", response_model=ApiEnvelope[TripOut], status_code=status.HTTP_201_CREATED)
def plan_trip(payload: TripCreate, request: Request) -> ApiEnvelope[TripOut]:
    store: SQLiteStore = request.app.state.store
    dep = _parse_iso(payload.departure_at) if payload.departure_at else datetime.now(timezone.utc)
    arr = dep + timedelta(minutes=payload.eta_min + payload.delay_margin_min)
    dep_iso = dep.isoformat()
    arr_iso = arr.isoformat()

    with store.connection() as conn:
        overlap = conn.execute(
            """
            SELECT COUNT(*) FROM mobility_trips
            WHERE visibility_scope = ?
              AND NOT (arrival_eta_at <= ? OR departure_at >= ?);
            """,
            (payload.visibility_scope, dep_iso, arr_iso),
        ).fetchone()[0]
        conflict = int(overlap) > 0
        notice = None
        if conflict or payload.delay_margin_min > 0:
            eta_total = payload.eta_min + payload.delay_margin_min
            notice = (
                f"Voy saliendo hacia {payload.destination.strip()} en {payload.transport_mode}. "
                f"Estimo llegar en ~{eta_total} min; te aviso cualquier cambio."
            )

        trip_id = str(uuid.uuid4())
        conn.execute(
            """
            INSERT INTO mobility_trips (
                id, origin, destination, transport_mode, eta_min, departure_at,
                arrival_eta_at, delay_margin_min, conflict_detected, notice_message,
                visibility_scope, source_node, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                trip_id,
                payload.origin.strip().replace("\x00", ""),
                payload.destination.strip().replace("\x00", ""),
                payload.transport_mode,
                payload.eta_min,
                dep_iso,
                arr_iso,
                payload.delay_margin_min,
                int(conflict),
                notice,
                payload.visibility_scope,
                payload.source_node,
                utc_now_iso(),
            ),
        )
        row = conn.execute("SELECT * FROM mobility_trips WHERE id = ?;", (trip_id,)).fetchone()
    return ApiEnvelope(ok=True, data=_row_to_trip(row))


@router.get("", response_model=ApiEnvelope[list[TripOut]])
def list_trips(
    request: Request,
    visibility_scope: VisibilityScope = Query(default="private"),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
) -> ApiEnvelope[list[TripOut]]:
    store: SQLiteStore = request.app.state.store
    offset = (page - 1) * limit
    with store.connection() as conn:
        total = int(
            conn.execute(
                "SELECT COUNT(*) FROM mobility_trips WHERE visibility_scope = ?;",
                (visibility_scope,),
            ).fetchone()[0]
        )
        rows = conn.execute(
            """
            SELECT * FROM mobility_trips
            WHERE visibility_scope = ?
            ORDER BY departure_at DESC
            LIMIT ? OFFSET ?;
            """,
            (visibility_scope, limit, offset),
        ).fetchall()
    items = [_row_to_trip(r) for r in rows]
    return ApiEnvelope(
        ok=True,
        data=items,
        meta=PageMeta(page=page, limit=limit, total=total, hasMore=(offset + len(items)) < total),
    )
