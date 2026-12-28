# STRUCTURE — Lexai Ultimate (Phase 1)

Local-first cognitive assistant backend (FastAPI + SQLite WAL) with hybrid failover (Colab T4 + cPanel mirror `ia.lexsank.xyz` + DDNS `localpc.lexsank.xyz`).

## Layout
- `app/main.py` — `create_app()`, `app`, lifespan, CORS, security headers, `/api/v1/health`, `/api/v1/ddns/status`, `/api/v1/orchestrate/status`, `/api/v1/telemetry`.
- `app/config.py` — `Settings` (Pydantic BaseSettings), `get_settings()`.
- `app/storage/schemas.py` — `ApiEnvelope[T]`, `HealthPublicPayload`, `TelemetryPayload`, `DdnsStatusPayload`, `JobRunRecord`, `VisibilityScope`.
- `app/storage/migrations.py` — `SCHEMA_SQL` (17 tablas SQLite WAL aditivas con índices FK).
- `app/storage/db.py` — `SQLiteStore` (WAL, `busy_timeout`, `foreign_keys=ON`, `job_locks`, `job_runs`, `request_metrics`, `idempotency_keys`).
- `app/core/security.py` — `verify_bearer_token()`, `require_admin_telemetry_token()`, `require_mobile_or_admin_token()`, `require_api_token`, `filter_by_visibility_scope()`, `sanitize_error_code()`, `SECURITY_HEADERS`.
- `app/core/context_engine.py` — `ContextEngine` (scoped KV backed by SQLite).
- `app/core/orchestrator.py` — `Orchestrator` (parallel health checks, `topology_summary()`).
- `app/clients/colab_client.py` — `ColabAPIClient` (`/health`, `/tts/clone`, `/tts/synthesize`, `/vision/receipt`).
- `app/clients/tts_client.py` — `TTSClient` (`local | colab | auto` fallback).
- `app/clients/cpanel_client.py` — `CPanelMirrorClient` (`ia.lexsank.xyz` health/heartbeat/queue/ack).
- `app/clients/drive_client.py` — `DriveClient` (snapshots JSON atómicos hacia carpeta Drive `1OwCTlX2i-1u0LruhilXifP7jHdnfACtp`, `POST /api/v1/backup/drive`).
- `app/workers/ddns_updater.py` — `DdnsUpdater` (TTL lock, retry/backoff with jitter, never leaks URL).
- `app/workers/mirror_sync.py` — `MirrorSyncWorker` (heartbeat + drain/ack `sync_queue` from `ia.lexsank.xyz`, TTL lock).
- `app/modules/tasks_work.py` — M1 CRUD (`/api/v1/tasks`: tareas, instalaciones, incidentes, paginación, `Idempotency-Key`, `visibility_scope`).
- `app/modules/debts_favors.py` — M2 (`/api/v1/debts-favors` y `/balance`: cuentas por cobrar/pagar y economía de favores).
- `app/modules/daily_check.py` — M3 (`/api/v1/daily-checks` y `/summary`: chequeo matutino, energía, indisponibilidad y tiempos muertos).
- `app/modules/mobility.py` — M4 (`/api/v1/mobility`: ETA, detección de empalmes y aviso sugerido).
- `app/modules/finance.py` — M5 (`/api/v1/finance/entries` y `/summary`: multimoneda `VES/COP/USD/USDT` en enteros exactos, IVA, disponible vs comprometido).
- `app/modules/decisions.py` — M6 (`/api/v1/decisions/evaluate` y `/history`: cruce M1+M5+M10 en tiempo real).
- `app/modules/social_graph.py` — M7/M9 (`/api/v1/social/contacts`, `/edges`, `/context`: grafo social y contexto situacional de terceros).
- `app/modules/conflicts.py` — M8 (`/api/v1/conflicts`: compartimentación `circle_scope`, legitimidad y escalada).
- `app/modules/somatic.py` — M10 (`/api/v1/somatic` y `/latest`: hidratación, hambre, fatiga, dolor, tensión y señales sutiles).
- `app/modules/metacognition.py` — M11 (`/api/v1/metacognition` y `/calibration`: reflexiones, intuiciones, valores, espacio negativo y calibración semanal).
- `app/modules/media_ai.py` — IA media (`/api/v1/tts/synthesize` y `/api/v1/vision/receipt`, protegidos con Bearer).
- `colab/lexai_colab_server.ipynb` — Colab GPU T4 FastAPI server + Cloudflare Tunnel.
- `cpanel_mirror/` — lightweight PHP 8+ / SQLite WAL 24/7 contingency mirror deployed to `https://ia.lexsank.xyz` (`/public_html/ia`): `index.php`, `src/Db.php`, `src/Security.php`, `.htaccess`, `data/.htaccess`, `config.example.php` (`config.local.php` gitignored).
- `cpanel_mirror/pwa/` — offline-first mobile PWA v4 deployed to `https://ia.lexsank.xyz/pwa/` (`index.html`, `styles.css`, `wav_recorder.js`, `app.js`, `sw.js`, `manifest.webmanifest`, `icon.svg`, `.htaccess` same-origin CSP with `media-src 'self' blob:`).
- `tests/test_health_and_ddns.py`, `tests/test_phase2_modules.py`, `tests/test_phase3_modules.py`, `tests/test_mirror_sync.py` — isolated pytest suites (15 tests passing).
