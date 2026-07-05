"""Human-in-the-Loop Approval für privilegierte Aktionen (Phase 2).

Bevor ein Agent eine destruktive/tool-basierte Aktion ausführt (Command-Exec,
git push, gh PR …), wird sie hier als *pending* registriert. Ein Admin gibt sie
über die Admin-API frei oder lehnt sie ab. Erst dann darf die Aktion laufen.

Speicher ist prozessweit in-memory. HINWEIS: Im Queue-Backend (Worker != Web-
Prozess) muss der Store später auf Redis umgestellt werden, damit Freigabe (Web)
und Ausführung (Worker) denselben Zustand sehen. Die API bleibt dabei gleich.
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


class ApprovalRequired(Exception):
    """Wird geworfen, wenn eine Aktion auf ihre Freigabe wartet."""

    def __init__(self, action_id: str) -> None:
        super().__init__(f"Aktion {action_id} benötigt Admin-Freigabe.")
        self.action_id = action_id


@dataclass
class PendingAction:
    action_id: str
    kind: str
    payload: dict[str, Any]
    status: str = "pending"  # pending | approved | rejected
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    decided_at: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "action_id": self.action_id,
            "kind": self.kind,
            "payload": self.payload,
            "status": self.status,
            "created_at": self.created_at,
            "decided_at": self.decided_at,
        }


class ApprovalStore:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._actions: dict[str, PendingAction] = {}

    def request(self, kind: str, payload: dict[str, Any]) -> str:
        """Eine freigabepflichtige Aktion registrieren; gibt die Action-ID zurück."""
        action_id = f"act_{uuid.uuid4().hex[:16]}"
        with self._lock:
            self._actions[action_id] = PendingAction(
                action_id=action_id, kind=kind, payload=payload
            )
        return action_id

    def get(self, action_id: str) -> PendingAction | None:
        with self._lock:
            return self._actions.get(action_id)

    def list(self, status: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            items = list(self._actions.values())
        if status:
            items = [a for a in items if a.status == status]
        return [a.as_dict() for a in items]

    def _decide(self, action_id: str, status: str) -> PendingAction | None:
        with self._lock:
            action = self._actions.get(action_id)
            if action is None or action.status != "pending":
                return None
            action.status = status
            action.decided_at = datetime.now(timezone.utc).isoformat()
            return action

    def approve(self, action_id: str) -> PendingAction | None:
        return self._decide(action_id, "approved")

    def reject(self, action_id: str) -> PendingAction | None:
        return self._decide(action_id, "rejected")

    def is_approved(self, action_id: str) -> bool:
        action = self.get(action_id)
        return action is not None and action.status == "approved"

    def reset(self) -> None:
        with self._lock:
            self._actions.clear()


_store: ApprovalStore | None = None


def get_approval_store() -> ApprovalStore:
    global _store
    if _store is None:
        _store = ApprovalStore()
    return _store
