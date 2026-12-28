# LexSank - lexsank@lexsank.xyz - http://lexsank.xyz
# Creado: 2026-12-28 | Editado: 2026-12-28
"""Módulo 5: Monitor Financiero Multimoneda (VES, COP, USD, USDT) con enteros exactos."""

from __future__ import annotations

import json
import uuid
from typing import Any, Literal

from fastapi import APIRouter, Header, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field

from app.storage.db import SQLiteStore, utc_now_iso
from app.storage.schemas import ApiEnvelope, PageMeta, VisibilityScope

AccountType = Literal["banco", "binance", "efectivo"]
CurrencyCode = Literal["VES", "COP", "USD", "USDT"]
EntryType = Literal["income", "expense", "transfer", "balance_snapshot"]
FundStatus = Literal["disponible", "comprometido"]
SourceNode = Literal["local", "colab", "cpanel", "mobile"]

router = APIRouter(prefix="/api/v1/finance", tags=["M5 - Finance Multimoneda"])


class FinanceEntryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    account_type: AccountType
    account_name: str = Field(min_length=1, max_length=80)
    currency: CurrencyCode
    entry_type: EntryType
    amount_cents: int = Field(ge=0)
    tax_iva_cents: int = Field(default=0, ge=0)
    status: FundStatus = "disponible"
    description: str = Field(min_length=2, max_length=240)
    payer: str | None = Field(default=None, max_length=100)
    is_unnecessary: bool = False
    bills_breakdown: dict[str, int] | None = None
    visibility_scope: VisibilityScope = "private"
    source_node: SourceNode = "local"
    occurred_at: str | None = None


class FinanceEntryOut(BaseModel):
    id: str
    account_type: AccountType
    account_name: str
    currency: CurrencyCode
    entry_type: EntryType
    amount_cents: int
    tax_iva_cents: int
    status: FundStatus
    description: str
    payer: str | None
    is_unnecessary: bool
    bills_breakdown: dict[str, int] | None
    visibility_scope: VisibilityScope
    source_node: SourceNode
    occurred_at: str
    created_at: str


class CurrencySummary(BaseModel):
    currency: CurrencyCode
    income_cents: int = 0
    expense_cents: int = 0
    disponible_net_cents: int = 0
    comprometido_cents: int = 0
    iva_total_cents: int = 0
    unnecessary_count: int = 0


def _row_to_entry(row: Any) -> FinanceEntryOut:
    raw_bills = row["bills_breakdown_json"]
    bills = dict(json.loads(str(raw_bills))) if raw_bills else None
    return FinanceEntryOut(
        id=str(row["id"]),
        account_type=row["account_type"],
        account_name=str(row["account_name"]),
        currency=row["currency"],
        entry_type=row["entry_type"],
        amount_cents=int(row["amount_cents"]),
        tax_iva_cents=int(row["tax_iva_cents"]),
        status=row["status"],
        description=str(row["description"]),
        payer=str(row["payer"]) if row["payer"] is not None else None,
        is_unnecessary=bool(row["is_unnecessary"]),
        bills_breakdown=bills,
        visibility_scope=row["visibility_scope"],
        source_node=row["source_node"],
        occurred_at=str(row["occurred_at"]),
        created_at=str(row["created_at"]),
    )


@router.post("/entries", response_model=ApiEnvelope[FinanceEntryOut], status_code=status.HTTP_201_CREATED)
def create_finance_entry(
    payload: FinanceEntryCreate,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> ApiEnvelope[FinanceEntryOut]:
    store: SQLiteStore = request.app.state.store
    if idempotency_key:
        cached = store.get_idempotency(idempotency_key.strip(), "m5_create_entry")
        if cached is not None:
            return ApiEnvelope(ok=True, data=FinanceEntryOut.model_validate_json(cached))

    entry_id = str(uuid.uuid4())
    now = utc_now_iso()
    occurred = payload.occurred_at.strip() if payload.occurred_at else now
    bills_json = json.dumps(payload.bills_breakdown) if payload.bills_breakdown is not None else None
    payer = payload.payer.strip().replace("\x00", "") if payload.payer else None

    with store.connection() as conn:
        conn.execute(
            """
            INSERT INTO finance_entries (
                id, account_type, account_name, currency, entry_type,
                amount_cents, tax_iva_cents, status, description, payer,
                is_unnecessary, bills_breakdown_json, visibility_scope,
                source_node, occurred_at, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                entry_id,
                payload.account_type,
                payload.account_name.strip().replace("\x00", ""),
                payload.currency,
                payload.entry_type,
                payload.amount_cents,
                payload.tax_iva_cents,
                payload.status,
                payload.description.strip().replace("\x00", ""),
                payer,
                int(payload.is_unnecessary),
                bills_json,
                payload.visibility_scope,
                payload.source_node,
                occurred,
                now,
            ),
        )
        row = conn.execute("SELECT * FROM finance_entries WHERE id = ?;", (entry_id,)).fetchone()

    out = _row_to_entry(row)
    if idempotency_key:
        store.save_idempotency(idempotency_key.strip(), "m5_create_entry", out.model_dump_json())
    return ApiEnvelope(ok=True, data=out)


@router.get("/entries", response_model=ApiEnvelope[list[FinanceEntryOut]])
def list_finance_entries(
    request: Request,
    currency: CurrencyCode | None = Query(default=None),
    account_type: AccountType | None = Query(default=None),
    fund_status: FundStatus | None = Query(default=None, alias="status"),
    entry_type: EntryType | None = Query(default=None),
    visibility_scope: VisibilityScope = Query(default="private"),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
) -> ApiEnvelope[list[FinanceEntryOut]]:
    store: SQLiteStore = request.app.state.store
    clauses = ["visibility_scope = ?"]
    params: list[Any] = [visibility_scope]
    if currency is not None:
        clauses.append("currency = ?")
        params.append(currency)
    if account_type is not None:
        clauses.append("account_type = ?")
        params.append(account_type)
    if fund_status is not None:
        clauses.append("status = ?")
        params.append(fund_status)
    if entry_type is not None:
        clauses.append("entry_type = ?")
        params.append(entry_type)

    where_sql = " AND ".join(clauses)
    offset = (page - 1) * limit
    with store.connection() as conn:
        total = int(conn.execute(f"SELECT COUNT(*) FROM finance_entries WHERE {where_sql};", params).fetchone()[0])
        rows = conn.execute(
            f"SELECT * FROM finance_entries WHERE {where_sql} ORDER BY occurred_at DESC LIMIT ? OFFSET ?;",
            [*params, limit, offset],
        ).fetchall()

    items = [_row_to_entry(r) for r in rows]
    return ApiEnvelope(
        ok=True,
        data=items,
        meta=PageMeta(page=page, limit=limit, total=total, hasMore=(offset + len(items)) < total),
    )


@router.get("/summary", response_model=ApiEnvelope[list[CurrencySummary]])
def finance_summary(
    request: Request,
    visibility_scope: VisibilityScope = Query(default="private"),
) -> ApiEnvelope[list[CurrencySummary]]:
    store: SQLiteStore = request.app.state.store
    with store.connection() as conn:
        rows = conn.execute(
            """
            SELECT
                currency,
                SUM(CASE WHEN entry_type = 'income' THEN amount_cents ELSE 0 END) AS inc,
                SUM(CASE WHEN entry_type = 'expense' THEN amount_cents ELSE 0 END) AS exp,
                SUM(CASE WHEN status = 'comprometido' THEN amount_cents ELSE 0 END) AS comp,
                SUM(CASE WHEN entry_type = 'expense' AND status = 'comprometido' THEN amount_cents ELSE 0 END) AS exp_comp,
                SUM(tax_iva_cents) AS iva,
                SUM(CASE WHEN is_unnecessary = 1 THEN 1 ELSE 0 END) AS unnec
            FROM finance_entries
            WHERE visibility_scope = ?
            GROUP BY currency
            ORDER BY currency ASC;
            """,
            (visibility_scope,),
        ).fetchall()

    result = [
        CurrencySummary(
            currency=r["currency"],
            income_cents=int(r["inc"] or 0),
            expense_cents=int(r["exp"] or 0),
            disponible_net_cents=int(r["inc"] or 0) - int(r["exp"] or 0) - (int(r["comp"] or 0) - int(r["exp_comp"] or 0)),
            comprometido_cents=int(r["comp"] or 0),
            iva_total_cents=int(r["iva"] or 0),
            unnecessary_count=int(r["unnec"] or 0),
        )
        for r in rows
    ]
    return ApiEnvelope(ok=True, data=result)
