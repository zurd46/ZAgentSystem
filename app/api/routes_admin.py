"""Admin-API-Router – nur mit gültigem API-Key zugänglich."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from loguru import logger

from app.api.deps import verify_admin_api_key
from app.observability.audit import audit

router = APIRouter(
    prefix="/admin",
    dependencies=[Depends(verify_admin_api_key)],
    tags=["Admin"],
)

#: Feldnamen, deren Werte in der Config-Ausgabe maskiert werden müssen.
_SENSITIVE_MARKERS = ("key", "secret", "password", "token")


def _mask(value: Any) -> Any:
    if isinstance(value, str) and value:
        return value[:4] + "…" + f"({len(value)})"
    return value


def _mask_config(cfg: dict[str, Any]) -> dict[str, Any]:
    """Alle sensiblen Felder maskieren (Keys, Secrets, DB-URL mit Credentials)."""
    masked: dict[str, Any] = {}
    for name, value in cfg.items():
        lname = name.lower()
        if any(m in lname for m in _SENSITIVE_MARKERS):
            masked[name] = _mask(value)
        elif lname == "database_url" and isinstance(value, str) and "@" in value:
            # postgresql://user:pass@host/db -> Credentials entfernen
            masked[name] = value.split("@", 1)[0].split("://")[0] + "://***@" + value.split("@", 1)[1]
        else:
            masked[name] = value
    return masked


@router.post(
    "/reset",
    summary="System zurücksetzen",
    description="Löscht alle Workflows, den Kommunikationsverlauf und das RAG.",
)
async def reset_system() -> dict[str, str]:
    """Komplettes System zurücksetzen."""
    from app.orchestration.workflow import get_workflow_manager
    from app.communication.bus import get_communication_bus

    wm = get_workflow_manager()
    await wm.reset()

    bus = get_communication_bus()
    bus.reset()

    logger.warning("System zurückgesetzt (Admin-Aktion)")
    audit("admin.reset", target="system", detail={"scope": "workflows+bus+rag"})
    return {"status": "success", "message": "System zurückgesetzt."}


@router.get(
    "/config",
    summary="System-Konfiguration anzeigen",
    description="Zeigt die Konfiguration (Secrets maskiert).",
)
async def get_config() -> dict[str, Any]:
    """Konfiguration auslesen (alle Secrets maskiert)."""
    from app.config import settings

    audit("admin.config.read", target="settings")
    return _mask_config(settings.model_dump())