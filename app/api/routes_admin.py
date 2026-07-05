"""Admin-API-Router – nur mit gültigem API-Key zugänglich."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from loguru import logger

from app.api.deps import verify_admin_api_key

router = APIRouter(
    prefix="/admin",
    dependencies=[Depends(verify_admin_api_key)],
    tags=["Admin"],
)


@router.post(
    "/reset",
    summary="System zurücksetzen",
    description="Löscht alle Workflows, Status-Reports und den Kommunikationsverlauf.",
)
async def reset_system() -> dict[str, str]:
    """Komplettes System zurücksetzen (Workflows, Bus, StatusTracker)."""
    from app.orchestration.workflow import get_workflow_manager
    from app.communication.bus import get_communication_bus
    from app.communication.status import get_status_tracker

    wm = get_workflow_manager()
    await wm.reset()

    bus = get_communication_bus()
    bus.reset()

    tracker = get_status_tracker()
    tracker.reset()

    logger.warning("System zurückgesetzt (Admin-Aktion)")
    return {"status": "success", "message": "System zurückgesetzt."}


@router.get(
    "/config",
    summary="System-Konfiguration anzeigen",
    description="Zeigt die Konfiguration (Secrets maskiert).",
)
async def get_config() -> dict[str, Any]:
    """Konfiguration auslesen."""
    from app.config import settings

    config_dict = settings.model_dump()

    # Alle API-Keys maskieren
    sensitive_keys = [
        "api_key",
        "openai_api_key",
        "openrouter_api_key",
        "together_api_key",
        "lmstudio_api_key",
        "ollama_api_key",
        "llm_api_key",
    ]
    for key in sensitive_keys:
        if config_dict.get(key):
            config_dict[key] = config_dict[key][:8] + "..."

    return config_dict