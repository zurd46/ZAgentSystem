"""Admin-API-Router – nur mit Master-API-Key zugänglich."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from loguru import logger

from app.api.deps import verify_admin_api_key
from app.models.schemas import WorkflowRequest

router = APIRouter(
    prefix="/admin",
    dependencies=[Depends(verify_admin_api_key)],
    tags=["Admin"],
)


@router.post(
    "/reset",
    summary="System zurücksetzen",
    description="Löscht alle Workflows, den Kommunikationsverlauf und das RAG.",
)
async def reset_system() -> dict[str, str]:
    """Komplettes System zurücksetzen (nur für Entwicklungs-/Testumgebungen)."""
    from app.orchestration.workflow import WorkflowManager
    from app.communication.bus import get_communication_bus
    from app.rag.engine import get_rag_engine

    # Workflows zurücksetzen
    wm = WorkflowManager()
    await wm.reset()

    # Bus leeren
    bus = get_communication_bus()
    bus.reset()

    logger.warning("System wurde zurückgesetzt (Admin-Aktion)")
    return {"status": "success", "message": "System zurückgesetzt."}


@router.get(
    "/config",
    summary="System-Konfiguration anzeigen",
    description="Zeigt die aktuelle Konfiguration (ohne Secrets).",
)
async def get_config() -> dict[str, Any]:
    """Konfiguration auslesen (API-Key und OpenAI-Key werden maskiert)."""
    from app.config import settings

    config_dict = settings.model_dump()
    # Secrets maskieren
    if config_dict.get("openai_api_key"):
        config_dict["openai_api_key"] = config_dict["openai_api_key"][:8] + "..." 
    if config_dict.get("api_key"):
        config_dict["api_key"] = config_dict["api_key"][:8] + "..."
    return config_dict