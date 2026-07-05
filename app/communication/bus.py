"""Asynchroner Communication Bus für die Agenten-Kommunikation."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from loguru import logger

from app.models.enums import AgentRole
from app.models.schemas import AgentMessage


class CommunicationBus:
    """
    Zentraler Nachrichtenbus für die Agenten-Kommunikation.

    Features:
    - Direktnachrichten zwischen Agenten
    - Broadcast an alle Agenten
    - Rollen-basierte Subscriptions
    - Nachrichten-History
    """

    def __init__(self) -> None:
        self._subscribers: dict[AgentRole, list[Callable[[AgentMessage], Any]]] = {}
        self._message_history: list[AgentMessage] = []
        self._max_history: int = 1000

    def subscribe(self, role: AgentRole, callback: Callable[[AgentMessage], Any]) -> None:
        """Callback für Nachrichten an eine bestimmte Rolle registrieren."""
        if role not in self._subscribers:
            self._subscribers[role] = []
        self._subscribers[role].append(callback)

    def unsubscribe(self, role: AgentRole, callback: Callable[[AgentMessage], Any]) -> None:
        """Callback entfernen."""
        if role in self._subscribers:
            self._subscribers[role] = [
                cb for cb in self._subscribers[role] if cb is not callback
            ]

    async def send(self, message: AgentMessage) -> None:
        """
        Nachricht senden.

        - Mit recipient_role: Direktnachricht an den Agenten
        - Ohne recipient_role: Broadcast an alle außer Sender
        """
        self._message_history.append(message)
        if len(self._message_history) > self._max_history:
            self._message_history = self._message_history[-self._max_history:]

        logger.debug(
            f"  [Bus] {message.sender_role.value} → "
            f"{message.recipient_role.value if message.recipient_role else 'ALL'}"
        )

        if message.recipient_role:
            callbacks = self._subscribers.get(message.recipient_role, [])
            for cb in callbacks:
                try:
                    result = cb(message)
                    if hasattr(result, "__await__"):
                        await result
                except Exception as exc:
                    logger.error(f"Fehler bei Zustellung an {message.recipient_role}: {exc}")
        else:
            for role, callbacks in self._subscribers.items():
                if role == message.sender_role:
                    continue
                for cb in callbacks:
                    try:
                        result = cb(message)
                        if hasattr(result, "__await__"):
                            await result
                    except Exception as exc:
                        logger.error(f"Fehler bei Broadcast an {role}: {exc}")

    async def send_status_update(
        self,
        sender: AgentRole,
        workflow_id: str,
        task_id: str,
        status: str,
        details: str | None = None,
    ) -> None:
        """Status-Update (i.d.R. an den Orchestrator) senden."""
        message = AgentMessage(
            sender_role=sender,
            recipient_role=AgentRole.ORCHESTRATOR,
            workflow_id=workflow_id,
            task_id=task_id,
            content=details or status,
            message_type="status",
            metadata={"status": status},
        )
        await self.send(message)

    def get_history(
        self,
        workflow_id: str | None = None,
        role: AgentRole | None = None,
        limit: int = 50,
    ) -> list[AgentMessage]:
        """Nachrichtenverlauf abrufen, optional gefiltert."""
        messages = self._message_history
        if workflow_id:
            messages = [m for m in messages if m.workflow_id == workflow_id]
        if role:
            messages = [
                m
                for m in messages
                if m.sender_role == role or m.recipient_role == role
            ]
        return messages[-limit:]

    def reset(self) -> None:
        """Kompletten Verlauf löschen (Admin)."""
        count = len(self._message_history)
        self._message_history.clear()
        self._subscribers.clear()
        logger.warning(f"Communication Bus zurückgesetzt ({count} Nachrichten gelöscht)")


# Globaler Singleton
_bus_instance: CommunicationBus | None = None


def get_communication_bus() -> CommunicationBus:
    """Globalen Bus-Singleton abrufen."""
    global _bus_instance
    if _bus_instance is None:
        _bus_instance = CommunicationBus()
    return _bus_instance