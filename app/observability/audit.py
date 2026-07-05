"""Audit-Log für sicherheitsrelevante Aktionen.

Protokolliert privilegierte/destruktive Aktionen (Admin-Reset, Not-Stop, später
Tool-Ausführungen in Phase 2) strukturiert und nachvollziehbar. Aktuell wird in
den strukturierten Log-Strom geschrieben (JSON) – der zentral aggregiert werden
kann. Der Hook ist bewusst schlank gehalten, damit später eine DB-Tabelle oder
ein SIEM-Sink ergänzt werden kann, ohne Aufruferseiten zu ändern.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from loguru import logger


def audit(
    action: str,
    *,
    actor: str = "api-key",
    outcome: str = "success",
    target: str | None = None,
    detail: dict[str, Any] | None = None,
) -> None:
    """Ein Audit-Ereignis strukturiert festhalten."""
    event = {
        "audit": True,
        "action": action,
        "actor": actor,
        "outcome": outcome,
        "target": target,
        "detail": detail or {},
        "ts": datetime.now(timezone.utc).isoformat(),
    }
    logger.bind(audit=True).info(f"AUDIT {action} outcome={outcome} target={target}", **event)
