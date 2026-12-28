# LexSank - lexsank@lexsank.xyz - http://lexsank.xyz
# Creado: 2026-12-28 | Editado: 2026-12-28
"""Módulo 2: Deudas, Préstamos y Economía de Favores."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field

from app.storage.db import SQLiteStore, utc_now_iso
from app.storage.schemas import ApiEnvelope, PageMeta, VisibilityScope

Direction = Literal["por_cobrar", "por_pagar", "favor_pedido", "favor_recibido"]
CurrencyCode = Literal["VES", "COP", "USD", "USDT"]
DebtStatus = Literal["open", "settled", "cancelled"]
SourceNode = Literal["local", "colab", "cpanel", "mobile"]

router = APIRouter(prefix="/api/v1/debts-favors", tags=["M2 - Debts & Favors"])


class DebtFavorCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    counterparty: str = Field(min_length=2, max_length=120)
    direction: Direction
    amount_cents: int = Field(default=0, ge=0)
    currency: CurrencyCode | None = None
    time_min: int = Field(default=0, ge=0, le=10080)
    effort_score: int = Field(default=1, ge=1, le=10)
    energy_score: int = Field(default=1, ge=1, le=10)
    description: str = Field(min_length=2, max_length=400)
    due_date: str | None = Field(default=None, max_length=32)
    visibility_scope: VisibilityScope = "private"
    source_node: SourceNode = "local"


class DebtFavorUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: DebtStatus
    due_date: str | None = Field(default=None, max_length=32)


class DebtFavorOut(BaseModel):
    id: str
    counterparty: str
    direction: Direction
    amount_cents: int
    currency: CurrencyCode | None
    time_min: int
    effort_score: int
    energy_score: int
    description: str
    due_date: str | None
    status: DebtStatus
    visibility_scope: VisibilityScope
    source_node: SourceNode
    created_at: str
    updated_at: str


def _row_to_item(r: Any) -> DebtFavorOut:
    return DebtFavorOut(
        id=str(r["id"]),
        counterparty=str(r["counterparty"]),
        direction=r["direction"],
        amount_cents=int(r["amount_cents"]),
        currency=r["currency"],
        time_min=int(r["time_min"]),
        effort_score=int(r["effort_score"]),
        energy_score=int(r["energy_score"]),
        description=str(r["description"]),
        due_date=str(r["due_date"]) if r["due_date"] is not None else None,
        status=r["status"],
        visibility_scope=r["visibility_scope"],
        source_node=r["source_node"],
        created_at=str(r["created_at"]),
        updated_at=str(r["updated_at"]),
    )


@router.post("", response_model=ApiEnvelope[DebtFavorOut], status_code=status.HTTP_201_CREATED)
def create_debt_favor(payload: DebtFavorCreate, request: Request) -> ApiEnvelope[DebtFavorOut]:
    store: SQLiteStore = request.app.state.store
    item_id = str(uuid.uuid4())
    now = utc_now_iso()
    with store.connection() as conn:
        conn.execute(
            """
            INSERT INTO debts_favors (
                id, counterparty, direction, amount_cents, currency, time_min,
                effort_score, energy_score, description, due_date, status,
                visibility_scope, source_node, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'open', ?, ?, ?, ?);
            """,
            (
                item_id,
                payload.counterparty.strip().replace("\x00", ""),
                payload.direction,
                payload.amount_cents,
                payload.currency,
                payload.time_min,
                payload.effort_score,
                payload.energy_score,
                payload.description.strip().replace("\x00", ""),
                payload.due_date.strip() if payload.due_date else None,
                payload.visibility_scope,
                payload.source_node,
                now,
                now,
            ),
        )
        row = conn.execute("SELECT * FROM debts_favors WHERE id = ?;", (item_id,)).fetchone()
    return ApiEnvelope(ok=True, data=_row_to_item(row))


@router.get("", response_model=ApiEnvelope[list[DebtFavorOut]])
def list_debts_favors(
    request: Request,
    direction: Direction | None = Query(default=None),
    item_status: DebtStatus | None = Query(default=None, alias="status"),
    visibility_scope: VisibilityScope = Query(default="private"),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
) -> ApiEnvelope[list[DebtFavorOut]]:
    store: SQLiteStore = request.app.state.store
    clauses = ["visibility_scope = ?"]
    params: list[Any] = [visibility_scope]
    if direction is not None:
        clauses.append("direction = ?")
        params.append(direction)
    if item_status is not None:
        clauses.append("status = ?")
        params.append(item_status)

    where_sql = " AND ".join(clauses)
    offset = (page - 1) * limit
    with store.connection() as conn:
        total = int(conn.execute(f"SELECT COUNT(*) FROM debts_favors WHERE {where_sql};", params).fetchone()[0])
        rows = conn.execute(
            f"SELECT * FROM debts_favors WHERE {where_sql} ORDER BY created_at DESC LIMIT ? OFFSET ?;",
            [*params, limit, offset],
        ).fetchall()
    items = [_row_to_item(r) for r in rows]
    return ApiEnvelope(
        ok=True,
        data=items,
        meta=PageMeta(page=page, limit=limit, total=total, hasMore=(offset + len(items)) < total),
    )


@router.patch("/{item_id}", response_model=ApiEnvelope[DebtFavorOut])
def update_debt_favor(item_id: str, payload: DebtFavorUpdate, request: Request) -> ApiEnvelope[DebtFavorOut]:
    store: SQLiteStore = request.app.state.store
    with store.connection() as conn:
        cur = conn.execute(
            "UPDATE debts_favors SET status = ?, due_date = COALESCE(?, due_date), updated_at = ? WHERE id = ?;",
            (payload.status, payload.due_date, utc_now_iso(), item_id),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Registro no encontrado.")
        row = conn.execute("SELECT * FROM debts_favors WHERE id = ?;", (item_id,)).fetchone()
    return ApiEnvelope(ok=True, data=_row_to_item(row))


@router.get("/balance", response_model=ApiEnvelope[list[dict[str, Any]]])
def reciprocity_balance(
    request: Request,
    visibility_scope: VisibilityScope = Query(default="private"),
) -> ApiEnvelope[list[dict[str, Any]]]:
    store: SQLiteStore = request.app.state.store
    with store.connection() as conn:
        rows = conn.execute(
            """
            SELECT
                counterparty,
                SUM(CASE WHEN direction = 'por_cobrar' THEN amount_cents ELSE 0 END) AS receivable_cents,
                SUM(CASE WHEN direction = 'por_pagar' THEN amount_cents ELSE 0 END) AS payable_cents,
                SUM(CASE WHEN direction = 'favor_pedido' THEN (effort_score + energy_score) ELSE 0 END) AS favors_owed_weight,
                SUM(CASE WHEN direction = 'favor_recibido' THEN (effort_score + energy_score) ELSE 0 END) AS favors_given_weight
            FROM debts_favors
            WHERE visibility_scope = ? AND status = 'open'
            GROUP BY counterparty
            ORDER BY counterparty ASC;
            """,
            (visibility_scope,),
        ).fetchall()
    data = [
        {
            "counterparty": str(r["counterparty"]),
            "receivable_cents": int(r["receivable_cents"] or 0),
            "payable_cents": int(r["payable_cents"] or 0),
            "favors_owed_weight": int(r["favors_owed_weight"] or 0),
            "favors_given_weight": int(r["favors_given_weight"] or 0),
        }
        for r in rows
    ]
    return ApiEnvelope(ok=True, data=data)
