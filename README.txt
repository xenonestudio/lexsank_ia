# Proyecto Lexai Ultimate (Fases 1–3 + PWA + Espejo 24/7)

Extensión cognitiva, estratégica y operativa personal con arquitectura **local-first** y respaldo híbrido.

## Alcance actual
**Qué hace:**
- Expone el núcleo FastAPI con los 10 routers de los módulos **M1–M11**, protegidos con autenticación Bearer (`TELEMETRY_ADMIN_TOKEN` / `MOBILE_SYNC_TOKEN`).
- Expone `/api/v1/health`, `/api/v1/ddns/status`, `/api/v1/orchestrate/status`, `/api/v1/sync/status`, `/api/v1/telemetry`, `/api/v1/sync/run`, `/api/v1/tts/synthesize` y `/api/v1/vision/receipt`.
- Inicializa SQLite en modo WAL (17 tablas con claves foráneas, locks TTL, métricas e `idempotency_keys`).
- Sincroniza bidireccionalmente con el espejo Producción 1 (`https://ia.lexsank.xyz`, `/public_html/ia`) incluyendo `context_kv`, `tasks_work`, `daily_checks`, `finance_entries` y `somatic_logs`.
- Incluye **PWA móvil offline** en `https://ia.lexsank.xyz/pwa/` (cola `localStorage`, Service Worker y CSP same-origin).
- Incluye worker DDNS periódico para `localpc.lexsank.xyz`, script HTTPS (`scripts/start_local_https.ps1`) y notebook GPU T4 `colab/lexai_colab_server.ipynb` (`Qwen3-TTS`).

**Pendiente:**
- Sincronización directa contra Google Drive (`drive_client`) y conexión de un modelo VLM real en `/vision/receipt`.
- Separación futura de `app/storage/db.py` en `migrations.py` al seguir creciendo el esquema.

## Stack
- Python 3.12+ / 3.13, FastAPI, Pydantic v2, httpx, SQLite (WAL), pytest.
- Remoto opcional: Google Colab (GPU T4, Qwen3-TTS) + cPanel Producción 1 (`ia.lexsank.xyz`).

## Variables de entorno requeridas (solo en `.env` local, nunca en Git)
- `LEXAI_ENV`, `LEXAI_HOST`, `LEXAI_PORT`, `LEXAI_DB_PATH`
- `LOCAL_PUBLIC_BASE_URL`, `CPANEL_DDNS_UPDATE_URL`, `DDNS_UPDATE_INTERVAL_S`, `DDNS_REQUEST_TIMEOUT_S`
- `TTS_MODE`, `LOCAL_TTS_HOST`, `LOCAL_TTS_MODEL`, `TTS_LOCAL_PROBE_TIMEOUT_S`
- `COLAB_API_BASE_URL`, `COLAB_API_TOKEN`, `COLAB_REQUEST_TIMEOUT_S`
- `CPANEL_MIRROR_URL`, `CPANEL_DOC_ROOT`, `CPANEL_API_TOKEN`, `CPANEL_REQUEST_TIMEOUT_S`
- `MOBILE_SYNC_TOKEN`, `TELEMETRY_ADMIN_TOKEN`
- `GOOGLE_DRIVE_FOLDER_ID`, `GOOGLE_APPLICATION_CREDENTIALS`
- `MASTER_ADMIN_USERNAME`, `MASTER_ADMIN_EMAIL`, `MASTER_ADMIN_PASSWORD`

## Uso rápido (Windows PowerShell)
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8080 --reload
```

## Pruebas
```powershell
pytest -q
```
