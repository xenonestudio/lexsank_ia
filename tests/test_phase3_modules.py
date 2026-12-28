# LexSank - lexsank@lexsank.xyz - http://lexsank.xyz
# Creado: 2026-12-28 | Editado: 2026-12-28
"""Pruebas aisladas de Fase 3: M2, M4, M6, M7, M8, M9, M10 y M11."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def _client(tmp_path: Path) -> TestClient:
    settings = Settings(
        LEXAI_ENV="test",
        LEXAI_DB_PATH=str(tmp_path / "phase3.sqlite3"),
        COLAB_API_BASE_URL="",
        TELEMETRY_ADMIN_TOKEN="test-admin-token",
    )
    return TestClient(
        create_app(settings, start_background_workers=False),
        headers={"Authorization": "Bearer test-admin-token"},
    )


def test_m2_debts_favors_balance(tmp_path: Path) -> None:
    client = _client(tmp_path)
    assert client.post(
        "/api/v1/debts-favors",
        json={
            "counterparty": "Carlos",
            "direction": "por_cobrar",
            "amount_cents": 5000,
            "currency": "USD",
            "description": "Préstamo corto",
        },
    ).status_code == 201
    assert client.post(
        "/api/v1/debts-favors",
        json={
            "counterparty": "Carlos",
            "direction": "favor_recibido",
            "effort_score": 6,
            "energy_score": 5,
            "description": "Apoyo con traslado",
        },
    ).status_code == 201

    bal = client.get("/api/v1/debts-favors/balance")
    assert bal.status_code == 200
    carlos = bal.json()["data"][0]
    assert carlos["receivable_cents"] == 5000
    assert carlos["favors_given_weight"] == 11


def test_m4_mobility_overlap_detection(tmp_path: Path) -> None:
    client = _client(tmp_path)
    r1 = client.post(
        "/api/v1/mobility",
        json={
            "origin": "Casa",
            "destination": "Cliente A",
            "transport_mode": "moto",
            "eta_min": 30,
            "departure_at": "2026-12-28T15:00:00+00:00",
        },
    )
    r2 = client.post(
        "/api/v1/mobility",
        json={
            "origin": "Casa",
            "destination": "Cliente B",
            "transport_mode": "taxi",
            "eta_min": 25,
            "departure_at": "2026-12-28T15:15:00+00:00",
        },
    )
    assert r1.status_code == 201 and r1.json()["data"]["conflict_detected"] is False
    assert r2.status_code == 201 and r2.json()["data"]["conflict_detected"] is True
    assert r2.json()["data"]["notice_message"] is not None


def test_m6_decision_engine_crosses_m5_and_m10(tmp_path: Path) -> None:
    client = _client(tmp_path)
    client.post(
        "/api/v1/finance/entries",
        json={
            "account_type": "efectivo",
            "account_name": "Caja",
            "currency": "USD",
            "entry_type": "income",
            "amount_cents": 2000,
            "description": "Ingreso día",
        },
    )
    res = client.post(
        "/api/v1/decisions/evaluate",
        json={
            "question": "¿Comprar herramienta ahora?",
            "estimated_cost_cents": 5000,
            "currency": "USD",
        },
    )
    assert res.status_code == 200
    assert res.json()["data"]["liquidity_guard"] == "tight_budget"


def test_m7_m9_social_graph_and_context(tmp_path: Path) -> None:
    client = _client(tmp_path)
    c1 = client.post(
        "/api/v1/social/contacts",
        json={"name": "Ana", "relation_type": "amigo_cercano", "relevance_weight": 9, "trust_score": 85},
    ).json()["data"]["id"]
    c2 = client.post(
        "/api/v1/social/contacts",
        json={"name": "Luis", "relation_type": "conocido", "relevance_weight": 4, "trust_score": 40},
    ).json()["data"]["id"]
    edge = client.post(
        "/api/v1/social/edges",
        json={"source_contact_id": c1, "target_contact_id": c2, "edge_relation": "compañeros", "sentiment": "tense"},
    )
    assert edge.status_code == 201
    ctx = client.post(
        f"/api/v1/social/contacts/{c1}/context",
        json={"context_type": "seasonal", "summary": "Diciembre ocupado en familia", "impact_horizon": "corto"},
    )
    assert ctx.status_code == 201
    ctx_list = client.get(f"/api/v1/social/contacts/{c1}/context")
    assert len(ctx_list.json()["data"]) == 1


def test_m8_conflicts_m10_somatic_m11_metacognition(tmp_path: Path) -> None:
    client = _client(tmp_path)
    cf = client.post(
        "/api/v1/conflicts",
        json={
            "counterparty": "Cliente X",
            "circle_scope": "work",
            "summary": "Reclamo por garantía fuera de alcance",
            "legitimacy": "ambiguo",
            "escalation_level": "firmeza",
        },
    )
    assert cf.status_code == 201
    assert len(client.get("/api/v1/conflicts?circle_scope=private").json()["data"]) == 0
    assert len(client.get("/api/v1/conflicts?circle_scope=work").json()["data"]) == 1

    som = client.post(
        "/api/v1/somatic",
        json={"hydration_level": 7, "hunger_level": 3, "fatigue_level": 5, "mood": "enfocado"},
    )
    assert som.status_code == 201
    assert client.get("/api/v1/somatic/latest").json()["data"]["mood"] == "enfocado"

    meta = client.post(
        "/api/v1/metacognition",
        json={"entry_type": "core_value", "content": "Proteger mi palabra y paz mental", "week_key": "2026-W53"},
    )
    assert meta.status_code == 201
    cal = client.get("/api/v1/metacognition/calibration?week_key=2026-W53")
    assert cal.json()["data"]["counts_by_type"]["core_value"] == 1
