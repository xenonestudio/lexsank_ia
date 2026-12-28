# LexSank - lexsank@lexsank.xyz - http://lexsank.xyz
# Creado: 2026-12-28 | Editado: 2026-12-28
"""Módulo 7 & Módulo 9: Motor de Relaciones, Grafo Social y Contexto de Terceros."""

from __future__ import annotations

import json
import uuid
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field

from app.storage.db import SQLiteStore, utc_now_iso
from app.storage.schemas import ApiEnvelope, PageMeta, VisibilityScope

RelationType = Literal[
    "esposa", "hijo", "madre", "padre", "familia",
    "amigo_cercano", "amigo_lejano", "conocido", "vecino", "comunidad",
]
EdgeSentiment = Literal["positive", "neutral", "tense", "conflict"]
ContextType = Literal["work_schedule", "financial", "seasonal", "emotional", "circumstantial"]
ImpactHorizon = Literal["corto", "largo"]

router = APIRouter(prefix="/api/v1/social", tags=["M7/M9 - Social Graph & Third-Party Context"])


class ContactCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=120)
    relation_type: RelationType
    relevance_weight: int = Field(default=5, ge=1, le=10)
    trust_score: int = Field(default=50, ge=0, le=100)
    discretion_score: int = Field(default=50, ge=0, le=100)
    traits: dict[str, Any] = Field(default_factory=dict)
    visibility_scope: VisibilityScope = "private"


class EdgeCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_contact_id: str
    target_contact_id: str
    edge_relation: str = Field(min_length=2, max_length=80)
    sentiment: EdgeSentiment = "neutral"
    notes: str | None = Field(default=None, max_length=400)


class ThirdPartyContextCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    context_type: ContextType
    summary: str = Field(min_length=2, max_length=500)
    impact_horizon: ImpactHorizon = "corto"
    visibility_scope: VisibilityScope = "private"


@router.post("/contacts", response_model=ApiEnvelope[dict[str, Any]], status_code=status.HTTP_201_CREATED)
def create_contact(payload: ContactCreate, request: Request) -> ApiEnvelope[dict[str, Any]]:
    store: SQLiteStore = request.app.state.store
    cid = str(uuid.uuid4())
    now = utc_now_iso()
    with store.connection() as conn:
        conn.execute(
            """
            INSERT INTO contacts (
                id, name, relation_type, relevance_weight, trust_score, discretion_score,
                traits_json, visibility_scope, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                cid,
                payload.name.strip().replace("\x00", ""),
                payload.relation_type,
                payload.relevance_weight,
                payload.trust_score,
                payload.discretion_score,
                json.dumps(payload.traits, ensure_ascii=False),
                payload.visibility_scope,
                now,
                now,
            ),
        )
    return ApiEnvelope(ok=True, data={"id": cid, "name": payload.name.strip(), "relation_type": payload.relation_type})


@router.get("/contacts", response_model=ApiEnvelope[list[dict[str, Any]]])
def list_contacts(
    request: Request,
    relation_type: RelationType | None = Query(default=None),
    visibility_scope: VisibilityScope = Query(default="private"),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
) -> ApiEnvelope[list[dict[str, Any]]]:
    store: SQLiteStore = request.app.state.store
    clauses = ["visibility_scope = ?"]
    params: list[Any] = [visibility_scope]
    if relation_type is not None:
        clauses.append("relation_type = ?")
        params.append(relation_type)
    where_sql = " AND ".join(clauses)
    offset = (page - 1) * limit
    with store.connection() as conn:
        total = int(conn.execute(f"SELECT COUNT(*) FROM contacts WHERE {where_sql};", params).fetchone()[0])
        rows = conn.execute(
            f"SELECT * FROM contacts WHERE {where_sql} ORDER BY relevance_weight DESC, name ASC LIMIT ? OFFSET ?;",
            [*params, limit, offset],
        ).fetchall()
    items = [
        {
            "id": str(r["id"]),
            "name": str(r["name"]),
            "relation_type": str(r["relation_type"]),
            "relevance_weight": int(r["relevance_weight"]),
            "trust_score": int(r["trust_score"]),
            "discretion_score": int(r["discretion_score"]),
            "traits": dict(json.loads(str(r["traits_json"]))),
            "positive_count": int(r["positive_count"]),
            "negative_count": int(r["negative_count"]),
            "visibility_scope": str(r["visibility_scope"]),
        }
        for r in rows
    ]
    return ApiEnvelope(
        ok=True,
        data=items,
        meta=PageMeta(page=page, limit=limit, total=total, hasMore=(offset + len(items)) < total),
    )


@router.post("/edges", response_model=ApiEnvelope[dict[str, Any]], status_code=status.HTTP_201_CREATED)
def create_edge(payload: EdgeCreate, request: Request) -> ApiEnvelope[dict[str, Any]]:
    if payload.source_contact_id == payload.target_contact_id:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="No se permiten auto-vínculos.")
    store: SQLiteStore = request.app.state.store
    eid = str(uuid.uuid4())
    try:
        with store.connection() as conn:
            conn.execute(
                """
                INSERT INTO contact_edges (id, source_contact_id, target_contact_id, edge_relation, sentiment, notes, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?);
                """,
                (eid, payload.source_contact_id, payload.target_contact_id, payload.edge_relation.strip(), payload.sentiment, payload.notes, utc_now_iso()),
            )
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Contacto origen o destino inexistente.") from exc
    return ApiEnvelope(ok=True, data={"id": eid, "sentiment": payload.sentiment})


@router.post("/contacts/{contact_id}/context", response_model=ApiEnvelope[dict[str, Any]], status_code=status.HTTP_201_CREATED)
def add_third_party_context(
    contact_id: str,
    payload: ThirdPartyContextCreate,
    request: Request,
) -> ApiEnvelope[dict[str, Any]]:
    store: SQLiteStore = request.app.state.store
    ctx_id = str(uuid.uuid4())
    try:
        with store.connection() as conn:
            conn.execute(
                """
                INSERT INTO third_party_context (id, contact_id, context_type, summary, impact_horizon, visibility_scope, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    ctx_id,
                    contact_id,
                    payload.context_type,
                    payload.summary.strip().replace("\x00", ""),
                    payload.impact_horizon,
                    payload.visibility_scope,
                    utc_now_iso(),
                ),
            )
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Contacto no encontrado.") from exc
    return ApiEnvelope(ok=True, data={"id": ctx_id, "contact_id": contact_id, "context_type": payload.context_type})


@router.get("/contacts/{contact_id}/context", response_model=ApiEnvelope[list[dict[str, Any]]])
def list_third_party_context(
    contact_id: str,
    request: Request,
    visibility_scope: VisibilityScope = Query(default="private"),
) -> ApiEnvelope[list[dict[str, Any]]]:
    store: SQLiteStore = request.app.state.store
    with store.connection() as conn:
        rows = conn.execute(
            """
            SELECT id, context_type, summary, impact_horizon, created_at
            FROM third_party_context
            WHERE contact_id = ? AND visibility_scope = ?
            ORDER BY created_at DESC LIMIT 50;
            """,
            (contact_id, visibility_scope),
        ).fetchall()
    return ApiEnvelope(
        ok=True,
        data=[
            {
                "id": str(r["id"]),
                "context_type": str(r["context_type"]),
                "summary": str(r["summary"]),
                "impact_horizon": str(r["impact_horizon"]),
                "created_at": str(r["created_at"]),
            }
            for r in rows
        ],
    )
