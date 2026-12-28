# LexSank - lexsank@lexsank.xyz - http://lexsank.xyz
# Creado: 2026-12-28 | Editado: 2026-12-28
"""Validación de tokens Bearer, compartimentación visibility_scope y cabeceras seguras."""

from __future__ import annotations

import secrets
from typing import Iterable

from fastapi import Header, HTTPException, Request, status

from app.config import Settings
from app.storage.schemas import VisibilityScope

_SCOPE_MATRIX: dict[VisibilityScope, frozenset[VisibilityScope]] = {
    "private": frozenset({"private"}),
    "family": frozenset({"family"}),
    "partner": frozenset({"partner"}),
    "work": frozenset({"work"}),
    "public_sales": frozenset({"public_sales"}),
}


def verify_bearer_token(provided_header: str | None, expected_token: str) -> bool:
    """Compara tokens en tiempo constante para evitar timing attacks."""
    if not provided_header or not expected_token:
        return False
    scheme, _, token = provided_header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        return False
    return secrets.compare_digest(token.strip(), expected_token.strip())


def require_admin_telemetry_token(
    request: Request,
    authorization: str | None = Header(default=None),
) -> None:
    """Protege /api/v1/telemetry y rutas internas con TELEMETRY_ADMIN_TOKEN."""
    settings: Settings = request.app.state.settings
    if not verify_bearer_token(authorization, settings.TELEMETRY_ADMIN_TOKEN):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token de telemetría inválido o ausente.",
        )


def require_api_token(
    request: Request,
    authorization: str | None = Header(default=None),
) -> None:
    """Protege los módulos M1–M11 y rutas IA con Bearer válido."""
    settings: Settings = request.app.state.settings
    allowed = (settings.TELEMETRY_ADMIN_TOKEN, settings.MOBILE_SYNC_TOKEN)
    if not any(verify_bearer_token(authorization, tok) for tok in allowed if tok):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token de API inválido o ausente.",
        )


def filter_by_visibility_scope(
    records: Iterable[dict[str, object]],
    requested_scope: VisibilityScope,
) -> list[dict[str, object]]:
    """Impide cruce de información entre círculos no autorizados."""
    allowed = _SCOPE_MATRIX[requested_scope]
    return [r for r in records if str(r.get("visibility_scope", "private")) in allowed]


def sanitize_error_code(raw: str) -> str:
    """Normaliza códigos internos de error sin exponer secretos ni URLs."""
    cleaned = "".join(ch if ch.isalnum() or ch == "_" else "_" for ch in raw.upper())
    return cleaned[:48] or "INTERNAL_ERROR"


SECURITY_HEADERS: dict[str, str] = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
}
