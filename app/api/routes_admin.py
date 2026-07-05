"""Admin-API-Router – nur mit gültigem API-Key zugänglich."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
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


# ══════════════════════════════════════════════
#  Phase 2: Approval-Gate (Human-in-the-Loop)
# ══════════════════════════════════════════════


@router.get(
    "/approvals",
    summary="Freigabepflichtige Aktionen auflisten",
    description=(
        "Listet privilegierte Aktionen (z. B. Command-Ausführungen), die auf "
        "Admin-Freigabe warten. Optional nach Status gefiltert (pending/approved/rejected)."
    ),
)
async def list_approvals(
    status_filter: str | None = Query(default="pending", alias="status"),
) -> dict[str, Any]:
    from app.security.approval import get_approval_store

    actions = get_approval_store().list(status=status_filter)
    return {"count": len(actions), "actions": actions}


@router.post(
    "/approvals/{action_id}/approve",
    summary="Aktion freigeben",
    description="Gibt eine wartende privilegierte Aktion frei, sodass sie ausgeführt werden darf.",
)
async def approve_action(action_id: str) -> dict[str, Any]:
    from app.security.approval import get_approval_store

    action = get_approval_store().approve(action_id)
    if action is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Aktion {action_id} nicht gefunden oder bereits entschieden.",
        )
    audit("admin.approval.approve", target=action_id, detail={"kind": action.kind})
    return {"status": "approved", "action": action.as_dict()}


@router.post(
    "/approvals/{action_id}/reject",
    summary="Aktion ablehnen",
    description="Lehnt eine wartende privilegierte Aktion ab; sie wird nicht ausgeführt.",
)
async def reject_action(action_id: str) -> dict[str, Any]:
    from app.security.approval import get_approval_store

    action = get_approval_store().reject(action_id)
    if action is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Aktion {action_id} nicht gefunden oder bereits entschieden.",
        )
    audit("admin.approval.reject", target=action_id, detail={"kind": action.kind})
    return {"status": "rejected", "action": action.as_dict()}