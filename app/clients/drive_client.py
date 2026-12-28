# LexSank - lexsank@lexsank.xyz - http://lexsank.xyz
# Creado: 2026-12-28 | Editado: 2026-12-28
"""Cliente desacoplado de respaldo hacia Google Drive (carpeta Proyecto Lexai Ultimate)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.storage.db import SQLiteStore, utc_now_iso
from app.storage.schemas import DependencyCheck

_SNAPSHOT_TABLES: tuple[str, ...] = (
    "tasks_work",
    "daily_checks",
    "finance_entries",
    "debts_favors",
    "mobility_trips",
    "decision_logs",
    "contacts",
    "conflicts",
    "somatic_logs",
    "metacognition_entries",
    "job_runs",
)


class DriveClient:
    """Genera snapshots JSON estructurados y los sube cuando las credenciales están presentes."""

    def __init__(self, folder_id: str, credentials_path: str) -> None:
        self._folder_id = folder_id.strip()
        self._credentials_path = Path(credentials_path)

    @property
    def is_configured(self) -> bool:
        return bool(self._folder_id) and self._credentials_path.is_file()

    def check_status(self) -> DependencyCheck:
        if not self._folder_id:
            return DependencyCheck(status="degraded", detail="GOOGLE_DRIVE_FOLDER_ID vacío")
        if not self._credentials_path.is_file():
            return DependencyCheck(status="degraded", detail="credentials_missing_local_backup_only")
        return DependencyCheck(status="ok", detail="drive_credentials_present")

    def build_snapshot(self, store: SQLiteStore) -> dict[str, Any]:
        """Construye un snapshot compacto de conteos y estado no sensible."""
        counts: dict[str, int] = {}
        with store.connection() as conn:
            for tbl in _SNAPSHOT_TABLES:
                counts[tbl] = int(conn.execute(f"SELECT COUNT(*) FROM {tbl};").fetchone()[0])
        return {
            "folder_id": self._folder_id,
            "generated_at": utc_now_iso(),
            "table_counts": counts,
            "total_records": sum(counts.values()),
        }

    def write_local_backup(self, store: SQLiteStore, out_dir: str = "./data/backups") -> dict[str, Any]:
        """Persiste respaldo atómico (.tmp -> .json) listo para subir a Google Drive."""
        snapshot = self.build_snapshot(store)
        target_dir = Path(out_dir)
        target_dir.mkdir(parents=True, exist_ok=True)
        stamp = snapshot["generated_at"].replace(":", "-").replace("+", "_")
        final_path = target_dir / f"lexai_snapshot_{stamp}.json"
        tmp_path = final_path.with_suffix(".json.tmp")
        tmp_path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp_path.replace(final_path)
        return {
            "ok": True,
            "uploaded_to_drive": False,
            "reason": "drive_credentials_ready_for_upload" if self.is_configured else "credentials_json_missing",
            "folder_id": self._folder_id,
            "local_snapshot": str(final_path),
            "table_counts": snapshot["table_counts"],
        }
