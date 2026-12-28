# LexSank - lexsank@lexsank.xyz - http://lexsank.xyz
# Creado: 2026-12-28 | Editado: 2026-12-28
"""Esquemas Pydantic v2 y contrato estándar de respuesta API."""

from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")

HealthStatus = Literal["ok", "degraded", "down"]
VisibilityScope = Literal["private", "family", "partner", "work", "public_sales"]


class ErrorDetail(BaseModel):
    """Detalle estructurado de error sin fugas de stack trace ni PII."""

    model_config = ConfigDict(extra="forbid")

    code: str
    message: str
    fieldErrors: dict[str, str] | None = None


class PageMeta(BaseModel):
    """Metadatos opcionales de paginación y frescura."""

    model_config = ConfigDict(extra="forbid")

    page: int | None = None
    limit: int | None = None
    total: int | None = None
    hasMore: bool | None = None
    syncedAt: str | None = None


class ApiEnvelope(BaseModel, Generic[T]):
    """Sobre uniforme para todas las respuestas de la API /api/v1."""

    ok: bool
    data: T | None = None
    meta: PageMeta | None = None
    error: ErrorDetail | None = None


class DependencyCheck(BaseModel):
    """Estado puntual de una dependencia o nodo remoto."""

    status: HealthStatus
    latency_ms: float | None = None
    detail: str | None = None


class HealthPublicPayload(BaseModel):
    """Respuesta mínima para sondas públicas de disponibilidad."""

    ok: bool
    status: HealthStatus
    version: str
    environment: str
    uptime_sec: float
    timestamp: str
    checks: dict[str, DependencyCheck] = Field(default_factory=dict)


class JobRunRecord(BaseModel):
    """Registro de ejecución de un worker o tarea programada."""

    job_name: str
    started_at: str
    finished_at: str
    duration_ms: float
    status: Literal["ok", "error", "skipped"]
    items_processed: int = 0
    error_code: str | None = None


class TelemetryPayload(BaseModel):
    """Resumen operativo restringido a super_admin / token interno."""

    uptime_sec: float
    requests_total: int
    errors_4xx: int
    errors_5xx: int
    latency_avg_ms: float
    top_routes: dict[str, int]
    recent_jobs: list[JobRunRecord]
    nodes: dict[str, Any]


class DdnsStatusPayload(BaseModel):
    """Estado público no sensible del actualizador DDNS."""

    hostname: str
    configured: bool
    last_run_at: str | None = None
    last_status: Literal["ok", "error", "never", "skipped"] = "never"
    last_error_code: str | None = None
    interval_s: int
