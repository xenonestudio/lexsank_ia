# LexSank - lexsank@lexsank.xyz - http://lexsank.xyz
# Creado: 2026-12-28 | Editado: 2026-12-28
"""Gestión de conexión SQLite en modo WAL con claves foráneas y locks de workers."""

from __future__ import annotations

import sqlite3
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.storage.migrations import SCHEMA_SQL
from app.storage.schemas import JobRunRecord


def utc_now_iso() -> str:
    """Devuelve timestamp UTC en formato ISO-8601."""
    return datetime.now(timezone.utc).isoformat()


class SQLiteStore:
    """Almacén local-first SQLite seguro para concurrencia básica."""

    def __init__(self, db_path: str) -> None:
        self._db_path = Path(db_path)
        self._lock = threading.RLock()
        if self._db_path != Path(":memory:"):
            self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(
            str(self._db_path),
            timeout=10.0,
            isolation_level=None,
            check_same_thread=False,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA busy_timeout = 5000;")
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        """Context manager de conexión con cierre garantizado."""
        with self._lock:
            conn = self._connect()
            try:
                yield conn
            finally:
                conn.close()

    def init_schema(self) -> None:
        """Crea tablas e índices de forma idempotente."""
        with self.connection() as conn:
            conn.executescript(SCHEMA_SQL)

    def ping(self) -> float:
        """Comprueba salud de SQLite y devuelve latencia en ms."""
        t0 = time.perf_counter()
        with self.connection() as conn:
            conn.execute("SELECT 1;").fetchone()
        return round((time.perf_counter() - t0) * 1000.0, 2)

    def acquire_job_lock(self, job_name: str, owner_id: str, ttl_s: int) -> bool:
        """Adquiere un lock TTL anti-solapamiento para un worker."""
        now = time.time()
        expires = now + ttl_s
        with self.connection() as conn:
            conn.execute("BEGIN IMMEDIATE;")
            try:
                row = conn.execute(
                    "SELECT owner_id, expires_at_epoch FROM job_locks WHERE job_name = ?;",
                    (job_name,),
                ).fetchone()
                if row is not None and float(row["expires_at_epoch"]) > now and row["owner_id"] != owner_id:
                    conn.execute("ROLLBACK;")
                    return False
                conn.execute(
                    """
                    INSERT INTO job_locks (job_name, owner_id, expires_at_epoch)
                    VALUES (?, ?, ?)
                    ON CONFLICT(job_name) DO UPDATE SET
                        owner_id = excluded.owner_id,
                        expires_at_epoch = excluded.expires_at_epoch;
                    """,
                    (job_name, owner_id, expires),
                )
                conn.execute("COMMIT;")
                return True
            except Exception:
                conn.execute("ROLLBACK;")
                raise

    def release_job_lock(self, job_name: str, owner_id: str) -> None:
        """Libera el lock si pertenece al owner actual."""
        with self.connection() as conn:
            conn.execute(
                "DELETE FROM job_locks WHERE job_name = ? AND owner_id = ?;",
                (job_name, owner_id),
            )

    def record_job_run(self, record: JobRunRecord) -> None:
        """Registra la ejecución de un worker y aplica retención compacta."""
        with self.connection() as conn:
            conn.execute(
                """
                INSERT INTO job_runs
                    (job_name, started_at, finished_at, duration_ms, status, items_processed, error_code)
                VALUES (?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    record.job_name,
                    record.started_at,
                    record.finished_at,
                    record.duration_ms,
                    record.status,
                    record.items_processed,
                    record.error_code,
                ),
            )
            conn.execute(
                """
                DELETE FROM job_runs
                WHERE id NOT IN (SELECT id FROM job_runs ORDER BY id DESC LIMIT 500);
                """
            )

    def get_recent_jobs(self, limit: int = 20) -> list[JobRunRecord]:
        """Lista las últimas ejecuciones de workers."""
        safe_limit = max(1, min(limit, 100))
        with self.connection() as conn:
            rows = conn.execute(
                """
                SELECT job_name, started_at, finished_at, duration_ms, status, items_processed, error_code
                FROM job_runs
                ORDER BY id DESC
                LIMIT ?;
                """,
                (safe_limit,),
            ).fetchall()
        return [
            JobRunRecord(
                job_name=str(r["job_name"]),
                started_at=str(r["started_at"]),
                finished_at=str(r["finished_at"]),
                duration_ms=float(r["duration_ms"]),
                status=r["status"],
                items_processed=int(r["items_processed"]),
                error_code=str(r["error_code"]) if r["error_code"] is not None else None,
            )
            for r in rows
        ]

    def record_request_metric(self, route: str, status_code: int, latency_ms: float) -> None:
        """Guarda métrica compacta de solicitud HTTP sin PII ni IPs."""
        with self.connection() as conn:
            conn.execute(
                """
                INSERT INTO request_metrics (route, status_code, latency_ms, recorded_at)
                VALUES (?, ?, ?, ?);
                """,
                (route[:120], int(status_code), round(latency_ms, 2), utc_now_iso()),
            )

    def get_request_summary(self) -> dict[str, Any]:
        """Devuelve agregados de tráfico, errores y latencia."""
        with self.connection() as conn:
            agg = conn.execute(
                """
                SELECT
                    COUNT(*) AS total,
                    SUM(CASE WHEN status_code >= 400 AND status_code < 500 THEN 1 ELSE 0 END) AS e4,
                    SUM(CASE WHEN status_code >= 500 THEN 1 ELSE 0 END) AS e5,
                    COALESCE(AVG(latency_ms), 0.0) AS avg_ms
                FROM request_metrics;
                """
            ).fetchone()
            top_rows = conn.execute(
                """
                SELECT route, COUNT(*) AS cnt
                FROM request_metrics
                GROUP BY route
                ORDER BY cnt DESC
                LIMIT 10;
                """
            ).fetchall()
        return {
            "requests_total": int(agg["total"] or 0),
            "errors_4xx": int(agg["e4"] or 0),
            "errors_5xx": int(agg["e5"] or 0),
            "latency_avg_ms": round(float(agg["avg_ms"] or 0.0), 2),
            "top_routes": {str(r["route"]): int(r["cnt"]) for r in top_rows},
        }

    def get_idempotency(self, idem_key: str, scope: str) -> str | None:
        """Devuelve respuesta cacheada para una Idempotency-Key vigente."""
        now = time.time()
        with self.connection() as conn:
            row = conn.execute(
                """
                SELECT response_json, expires_at_epoch
                FROM idempotency_keys
                WHERE idem_key = ? AND scope = ?;
                """,
                (idem_key, scope),
            ).fetchone()
        if row is None or float(row["expires_at_epoch"]) <= now:
            return None
        return str(row["response_json"])

    def save_idempotency(self, idem_key: str, scope: str, response_json: str, ttl_s: int = 86400) -> None:
        """Persiste respuesta idempotente con TTL."""
        expires = time.time() + ttl_s
        with self.connection() as conn:
            conn.execute(
                """
                INSERT INTO idempotency_keys (idem_key, scope, response_json, expires_at_epoch)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(idem_key) DO UPDATE SET
                    scope = excluded.scope,
                    response_json = excluded.response_json,
                    expires_at_epoch = excluded.expires_at_epoch;
                """,
                (idem_key, scope, response_json, expires),
            )
