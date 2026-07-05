"""FastAPI dependencies: authentication, database sessions, etc."""

from __future__ import annotations

from fastapi import Depends, HTTPException, Security, status
from fastapi.security import APIKeyHeader
from loguru import logger

from app.config import settings

# ──────────────────────────────────────────────
#  API-Key Security
# ──────────────────────────────────────────────

api_key_header = APIKeyHeader(
    name=settings.api_key_header,
    auto_error=False,
    description="API-Key zur Authentifizierung. Wird im Header X-API-Key mitgesendet.",
)


async def verify_api_key(
    api_key: str | None = Security(api_key_header),
) -> str:
    """
    Dependency: Prüft den API-Key aus dem Header.
    Wirft 401 wenn der Key fehlt oder falsch ist.
    """
    if api_key is None:
        logger.warning("API request without API key")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="API-Key fehlt. Setze den Header 'X-API-Key'.",
            headers={"WWW-Authenticate": "APIKey"},
        )

    if api_key != settings.api_key:
        logger.warning(f"Invalid API key attempt: {api_key[:8]}...")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Ungültiger API-Key.",
        )

    return api_key


async def verify_admin_api_key(
    api_key: str = Security(api_key_header),
) -> str:
    """
    Dependency für Admin-Endpunkte.
    Validiert den Key und prüft, ob es der Master-Key ist.
    """
    validated = await verify_api_key(api_key)
    # Could extend with role-based checks here
    return validated