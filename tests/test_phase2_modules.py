# LexSank - lexsank@lexsank.xyz - http://lexsank.xyz
# Creado: 2026-12-28 | Editado: 2026-12-28
"""Pruebas aisladas de Fase 2: M1 (tareas/incidentes), M3 (chequeo diario) y M5 (finanzas)."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def _client(tmp_path: Path) -> TestClient:
    settings = Settings(
        LEXAI_ENV="test",
        LEXAI_DB_PATH=str(tmp_path / "phase2.sqlite3"),
        COLAB_API_BASE_URL="",
        TELEMETRY_ADMIN_TOKEN="test-admin-token",
    )
    return TestClient(
        create_app(settings, start_background_workers=False),
        headers={"Authorization": "Bearer test-admin-token"},
    )


def test_m1_m5_and_media_require_bearer_auth(tmp_path: Path) -> None:
    settings = Settings(
        LEXAI_ENV="test",
        LEXAI_DB_PATH=str(tmp_path / "auth_check.sqlite3"),
        TELEMETRY_ADMIN_TOKEN="test-admin-token",
        MOBILE_SYNC_TOKEN="test-mobile-token",
    )
    anon = TestClient(create_app(settings, start_background_workers=False))
    assert anon.get("/api/v1/tasks").status_code == 401
    assert anon.get("/api/v1/finance/summary").status_code == 401
    assert anon.post("/api/v1/tts/synthesize", json={"voice_id": "v1", "text": "hola"}).status_code == 401
    assert anon.post("/api/v1/vision/receipt").status_code == 401

    mobile = TestClient(
        create_app(settings, start_background_workers=False),
        headers={"Authorization": "Bearer test-mobile-token"},
    )
    assert mobile.get("/api/v1/tasks").status_code == 200
    assert mobile.get("/api/v1/daily-checks").status_code == 200
    assert mobile.get("/api/v1/finance/summary").status_code == 200
    assert mobile.get("/api/v1/somatic/latest").status_code == 200
    # Token móvil NO accede a módulos admin/estratégicos ni backup ni IA
    assert mobile.get("/api/v1/conflicts").status_code == 401
    assert mobile.get("/api/v1/metacognition").status_code == 401
    assert mobile.post("/api/v1/backup/drive").status_code == 401
    assert mobile.post("/api/v1/tts/synthesize", json={"voice_id": "v1", "text": "hola"}).status_code == 401

    admin = TestClient(
        create_app(settings, start_background_workers=False),
        headers={"Authorization": "Bearer test-admin-token"},
    )
    bkp = admin.post("/api/v1/backup/drive")
    assert bkp.status_code == 200
    assert bkp.json()["data"]["folder_id"] == "1OwCTlX2i-1u0LruhilXifP7jHdnfACtp"
    snap_path = Path(bkp.json()["data"]["local_snapshot"])
    assert snap_path.is_file()
    snap_path.unlink(missing_ok=True)


def test_m1_tasks_crud_and_idempotency(tmp_path: Path) -> None:
    client = _client(tmp_path)
    payload = {
        "title": "Instalar inversor 3kW",
        "category": "trabajo",
        "event_type": "canonico",
        "difficulty": "dificil",
        "duration_min": 180,
        "is_incident": False,
    }
    r1 = client.post("/api/v1/tasks", json=payload, headers={"Idempotency-Key": "idem-m1-001"})
    r2 = client.post("/api/v1/tasks", json=payload, headers={"Idempotency-Key": "idem-m1-001"})
    assert r1.status_code == 201
    assert r2.status_code == 201
    task_id = r1.json()["data"]["id"]
    assert task_id == r2.json()["data"]["id"]

    # Actualizar estado e incidente
    upd = client.patch(
        f"/api/v1/tasks/{task_id}",
        json={"status": "done", "is_incident": True, "execution_correct": True},
    )
    assert upd.status_code == 200
    assert upd.json()["data"]["status"] == "done"
    assert upd.json()["data"]["is_incident"] is True

    # Listar con paginación y filtro
    lst = client.get("/api/v1/tasks?is_incident=true&page=1&limit=10")
    assert lst.status_code == 200
    assert lst.json()["meta"]["total"] == 1

    # Compartimentación: public_sales no ve private
    other = client.get("/api/v1/tasks?visibility_scope=public_sales")
    assert other.json()["meta"]["total"] == 0

    # Eliminar
    rem = client.delete(f"/api/v1/tasks/{task_id}")
    assert rem.status_code == 200
    assert rem.json()["data"]["deleted"] is True


def test_m3_daily_checks_and_summary(tmp_path: Path) -> None:
    client = _client(tmp_path)
    c1 = client.post(
        "/api/v1/daily-checks",
        json={"check_type": "morning", "energy_level": 8, "notes": "Buen descanso"},
    )
    c2 = client.post(
        "/api/v1/daily-checks",
        json={"check_type": "unavailability", "unavailable_min": 45, "idle_min": 15},
    )
    assert c1.status_code == 201
    assert c2.status_code == 201

    today = c1.json()["data"]["created_at"][:10]
    summ = client.get(f"/api/v1/daily-checks/summary?date_utc={today}")
    assert summ.status_code == 200
    data = summ.json()["data"]
    assert data["checks_count"] == 2
    assert data["unavailable_min_total"] == 45
    assert data["idle_min_total"] == 15
    assert data["avg_energy_level"] == 8.0


def test_m5_finance_multimoneda_exact_cents(tmp_path: Path) -> None:
    client = _client(tmp_path)
    e1 = client.post(
        "/api/v1/finance/entries",
        json={
            "account_type": "binance",
            "account_name": "Binance Funding",
            "currency": "USDT",
            "entry_type": "income",
            "amount_cents": 15000,
            "status": "disponible",
            "description": "Pago instalación",
        },
    )
    e2 = client.post(
        "/api/v1/finance/entries",
        json={
            "account_type": "efectivo",
            "account_name": "Billetera",
            "currency": "USDT",
            "entry_type": "expense",
            "amount_cents": 2500,
            "tax_iva_cents": 400,
            "status": "comprometido",
            "description": "Repuestos",
            "is_unnecessary": False,
        },
    )
    e3 = client.post(
        "/api/v1/finance/entries",
        json={
            "account_type": "banco",
            "account_name": "Banco Nacional",
            "currency": "VES",
            "entry_type": "expense",
            "amount_cents": 50000,
            "description": "Café impulso",
            "is_unnecessary": True,
        },
    )
    assert e1.status_code == 201 and e2.status_code == 201 and e3.status_code == 201

    summ = client.get("/api/v1/finance/summary")
    assert summ.status_code == 200
    by_ccy = {item["currency"]: item for item in summ.json()["data"]}
    assert by_ccy["USDT"]["income_cents"] == 15000
    assert by_ccy["USDT"]["expense_cents"] == 2500
    assert by_ccy["USDT"]["comprometido_cents"] == 2500
    assert by_ccy["USDT"]["disponible_net_cents"] == 12500
    assert by_ccy["USDT"]["iva_total_cents"] == 400
    assert by_ccy["VES"]["unnecessary_count"] == 1
