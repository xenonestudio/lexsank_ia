# Proyecto Lexai Ultimate (Fase 1)

Extensión cognitiva, estratégica y operativa personal con arquitectura **local-first** y respaldo híbrido.

## Alcance actual (Fase 1)
**Qué hace:**
- Expone el núcleo FastAPI (`/api/v1/health`, `/api/v1/telemetry`, `/api/v1/orchestrate/status`, `/api/v1/ddns/status`).
- Inicializa SQLite en modo WAL con claves foráneas y tablas base para contexto, telemetría y ejecución de workers (`job_runs`, `job_locks`).
- Integra clientes asíncronos desacoplados para Google Colab T4 (`TTS` / visión de recibos), worker local Qwen3-TTS (`local | colab | auto`) y espejo Producción 1 (`https://ia.lexsank.xyz`, `/public_html/ia`).
- Incluye worker de actualización DDNS periódico con lock anti-solapamiento y reintentos con backoff para `localpc.lexsank.xyz`.
- Incluye notebook `colab/lexai_colab_server.ipynb` listo para desplegar en GPU T4.

**Qué no hace todavía:**
- No implementa aún los módulos funcionales M1–M11 (CRUD de tareas, finanzas, grafo social, etc.).
- No ejecuta clonación local en GPU (no se detectó GPU NVIDIA en este equipo; usar `TTS_MODE=colab`).
- No sincroniza aún contra Google Drive en tiempo real (preparado para Fase 2).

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
