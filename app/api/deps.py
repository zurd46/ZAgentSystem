"""FastAPI-Dependencies: API-Key-Authentifizierung."""

from __future__ import annotations

import secrets

from fastapi import HTTPException, Security, status
from fastapi.security import APIKeyHeader
from loguru import logger

from app.config import settings

# API-Key Security-Schema
api_key_header = APIKeyHeader(
    name=settings.api_key_header,
    auto_error=False,
    description="API-Key zur Authentifizierung. Wird im Header X-API-Key mitgesendet.",
)


def _matches(provided: str, expected: str) -> bool:
    """Konstant-zeit Vergleich (verhindert Timing-Angriffe auf den Key)."""
    if not expected:
        return False
    return secrets.compare_digest(provided.encode("utf-8"), expected.encode("utf-8"))


async def verify_api_key(
    api_key: str | None = Security(api_key_header),
) -> str:
    """
    Dependency: Prüft den API-Key aus dem Header.
    Wirft 401 wenn Key fehlt, 403 wenn Key falsch.
    """
    if api_key is None:
        logger.warning("API-Request ohne API-Key")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="API-Key fehlt. Setze den Header 'X-API-Key'.",
            headers={"WWW-Authenticate": "APIKey"},
        )

    if not _matches(api_key, settings.api_key):
        logger.warning(f"Ungültiger API-Key: {api_key[:8]}...")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Ungültiger API-Key.",
        )

    return api_key


async def verify_admin_api_key(
    api_key: str | None = Security(api_key_header),
) -> str:
    """Dependency für Admin-Endpunkte – erfordert den (separaten) Admin-Key.

    Außerhalb der Produktion fällt der Admin-Key auf den API-Key zurück
    (``effective_admin_api_key``); in Produktion ist er ein eigener, getrennter
    Key. So kann ein normaler API-Nutzer nicht das ganze System zurücksetzen.
    """
    if api_key is None:
        logger.warning("Admin-Request ohne API-Key")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="API-Key fehlt. Setze den Header 'X-API-Key'.",
            headers={"WWW-Authenticate": "APIKey"},
        )

    if not _matches(api_key, settings.effective_admin_api_key):
        logger.warning("Ungültiger Admin-API-Key")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Ungültiger Admin-API-Key.",
        )

    return api_key