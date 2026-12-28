# LexSank - lexsank@lexsank.xyz - http://lexsank.xyz
# Creado: 2026-12-28 | Editado: 2026-12-28
"""Pruebas aisladas de Fase 1: salud, telemetría protegida, compartimentación y DDNS."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.core.security import filter_by_visibility_scope
from app.main import create_app
from app.storage.db import SQLiteStore
from app.workers.ddns_updater import DdnsUpdater


def _test_settings(tmp_path: Path) -> Settings:
    return Settings(
        LEXAI_ENV="test",
        LEXAI_DB_PATH=str(tmp_path / "test_lexai.sqlite3"),
        COLAB_API_BASE_URL="",
        COLAB_API_TOKEN="test-colab-token",
        CPANEL_MIRROR_URL="https://ia.lexsank.xyz",
        CPANEL_DDNS_UPDATE_URL="https://lexsank.xyz/cpanelwebcall/FAKE_TOKEN_FOR_TEST",
        TELEMETRY_ADMIN_TOKEN="test-admin-token",
        TTS_MODE="colab",
    )


def test_health_and_security_headers(tmp_path: Path) -> None:
    app = create_app(_test_settings(tmp_path), start_background_workers=False)
    client = TestClient(app)
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True
    assert body["data"]["checks"]["db"]["status"] == "ok"
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert resp.headers["X-Frame-Options"] == "DENY"


def test_telemetry_requires_bearer_token(tmp_path: Path) -> None:
    app = create_app(_test_settings(tmp_path), start_background_workers=False)
    client = TestClient(app)

    unauth = client.get("/api/v1/telemetry")
    assert unauth.status_code == 401

    auth = client.get(
        "/api/v1/telemetry",
        headers={"Authorization": "Bearer test-admin-token"},
    )
    assert auth.status_code == 200
    assert auth.headers["Cache-Control"] == "no-store, private"
    assert auth.json()["ok"] is True


def test_ddns_status_never_leaks_secret_url(tmp_path: Path) -> None:
    app = create_app(_test_settings(tmp_path), start_background_workers=False)
    client = TestClient(app)
    resp = client.get("/api/v1/ddns/status")
    assert resp.status_code == 200
    raw = resp.text
    assert "FAKE_TOKEN_FOR_TEST" not in raw
    assert "cpanelwebcall" not in raw
    assert resp.json()["data"]["hostname"] == "localpc.lexsank.xyz"


def test_visibility_scope_isolation() -> None:
    sample = [
        {"id": 1, "visibility_scope": "private"},
        {"id": 2, "visibility_scope": "family"},
        {"id": 3, "visibility_scope": "public_sales"},
    ]
    scoped = filter_by_visibility_scope(sample, "public_sales")
    assert [r["id"] for r in scoped] == [3]


@pytest.mark.asyncio
async def test_ddns_updater_lock_and_execution(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store = SQLiteStore(str(tmp_path / "ddns.sqlite3"))
    updater = DdnsUpdater(
        store=store,
        update_url="https://lexsank.xyz/cpanelwebcall/FAKE_TOKEN_FOR_TEST",
        public_base_url="https://localpc.lexsank.xyz",
        interval_s=300,
    )

    class _FakeResponse:
        status_code = 200

    class _FakeClient:
        def __init__(self, **_kwargs: object) -> None:
            pass

        async def __aenter__(self) -> _FakeClient:
            return self

        async def __aexit__(self, *_args: object) -> None:
            return None

        async def get(self, _url: str) -> _FakeResponse:
            return _FakeResponse()

    monkeypatch.setattr(httpx, "AsyncClient", _FakeClient)

    record = await updater.run_once(max_retries=0)
    assert record.status == "ok"
    assert record.items_processed == 1
    assert updater.status().last_status == "ok"
