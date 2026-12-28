# LexSank - lexsank@lexsank.xyz - http://lexsank.xyz
# Creado: 2026-12-28 | Editado: 2026-12-28
"""Módulo 6: Motor de Toma de Decisiones Dinámico (cruce M1 + M3 + M5 + M10)."""

from __future__ import annotations

import json
import uuid
from typing import Any

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from app.storage.db import SQLiteStore, utc_now_iso
from app.storage.schemas import ApiEnvelope, VisibilityScope

router = APIRouter(prefix="/api/v1/decisions", tags=["M6 - Dynamic Decisions"])


class DecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=4, max_length=400)
    estimated_cost_cents: int = Field(default=0, ge=0)
    currency: str = Field(default="USD", pattern=r"^(VES|COP|USD|USDT)$")
    protects_work_continuity: bool = True
    visibility_scope: VisibilityScope = "private"


class DecisionOut(BaseModel):
    id: str
    question: str
    recommended_action: str
    liquidity_guard: str
    context_snapshot: dict[str, Any]
    created_at: str


@router.post("/evaluate", response_model=ApiEnvelope[DecisionOut])
def evaluate_decision(payload: DecisionRequest, request: Request) -> ApiEnvelope[DecisionOut]:
    store: SQLiteStore = request.app.state.store
    with store.connection() as conn:
        pending_tasks = int(
            conn.execute(
                "SELECT COUNT(*) FROM tasks_work WHERE visibility_scope = ? AND status IN ('pending', 'in_progress');",
                (payload.visibility_scope,),
            ).fetchone()[0]
        )
        open_incidents = int(
            conn.execute(
                "SELECT COUNT(*) FROM tasks_work WHERE visibility_scope = ? AND is_incident = 1 AND status != 'done';",
                (payload.visibility_scope,),
            ).fetchone()[0]
        )
        fin = conn.execute(
            """
            SELECT
                COALESCE(SUM(CASE WHEN entry_type = 'income' THEN amount_cents ELSE 0 END), 0) AS inc,
                COALESCE(SUM(CASE WHEN entry_type = 'expense' THEN amount_cents ELSE 0 END), 0) AS exp,
                COALESCE(SUM(CASE WHEN status = 'comprometido' THEN amount_cents ELSE 0 END), 0) AS comp,
                COALESCE(SUM(CASE WHEN entry_type = 'expense' AND status = 'comprometido' THEN amount_cents ELSE 0 END), 0) AS exp_comp
            FROM finance_entries
            WHERE visibility_scope = ? AND currency = ?;
            """,
            (payload.visibility_scope, payload.currency),
        ).fetchone()
        somatic = conn.execute(
            """
            SELECT hydration_level, hunger_level, fatigue_level, pain_level, partner_tension
            FROM somatic_logs
            WHERE visibility_scope = ?
            ORDER BY created_at DESC LIMIT 1;
            """,
            (payload.visibility_scope,),
        ).fetchone()

    disponible = int(fin["inc"]) - int(fin["exp"]) - (int(fin["comp"]) - int(fin["exp_comp"]))
    fatigue = int(somatic["fatigue_level"]) if somatic else None

    if payload.estimated_cost_cents > 0 and payload.estimated_cost_cents > disponible:
        liquidity_guard = "tight_budget"
        recommendation = (
            "Posponer o buscar alternativa de menor costo: el monto excede el saldo disponible "
            f"en {payload.currency}."
        )
    elif open_incidents > 0 and not payload.protects_work_continuity:
        liquidity_guard = "ok"
        recommendation = "Priorizar resolución de incidentes abiertos antes de asumir gastos o tareas no críticas."
    elif fatigue is not None and fatigue >= 8:
        liquidity_guard = "ok"
        recommendation = "Priorizar descanso/recuperación antes de decisiones exigentes o traslados riesgosos."
    else:
        liquidity_guard = "ok"
        recommendation = "Viable dentro del margen operativo actual; registrar compromiso si se ejecuta."

    snapshot: dict[str, Any] = {
        "currency": payload.currency,
        "disponible_net_cents": disponible,
        "estimated_cost_cents": payload.estimated_cost_cents,
        "pending_tasks": pending_tasks,
        "open_incidents": open_incidents,
        "latest_fatigue_level": fatigue,
    }
    dec_id = str(uuid.uuid4())
    now = utc_now_iso()
    with store.connection() as conn:
        conn.execute(
            """
            INSERT INTO decision_logs (id, question, recommended_action, liquidity_guard, context_snapshot_json, visibility_scope, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?);
            """,
            (dec_id, payload.question.strip(), recommendation, liquidity_guard, json.dumps(snapshot), payload.visibility_scope, now),
        )
    return ApiEnvelope(
        ok=True,
        data=DecisionOut(
            id=dec_id,
            question=payload.question.strip(),
            recommended_action=recommendation,
            liquidity_guard=liquidity_guard,
            context_snapshot=snapshot,
            created_at=now,
        ),
    )


@router.get("/history", response_model=ApiEnvelope[list[DecisionOut]])
def decision_history(
    request: Request,
    visibility_scope: VisibilityScope = Query(default="private"),
    limit: int = Query(default=20, ge=1, le=100),
) -> ApiEnvelope[list[DecisionOut]]:
    store: SQLiteStore = request.app.state.store
    with store.connection() as conn:
        rows = conn.execute(
            "SELECT * FROM decision_logs WHERE visibility_scope = ? ORDER BY created_at DESC LIMIT ?;",
            (visibility_scope, limit),
        ).fetchall()
    items = [
        DecisionOut(
            id=str(r["id"]),
            question=str(r["question"]),
            recommended_action=str(r["recommended_action"]),
            liquidity_guard=str(r["liquidity_guard"]),
            context_snapshot=dict(json.loads(str(r["context_snapshot_json"]))),
            created_at=str(r["created_at"]),
        )
        for r in rows
    ]
    return ApiEnvelope(ok=True, data=items)
