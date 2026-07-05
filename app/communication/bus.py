"""Asynchroner Communication Bus für Agenten-Kommunikation."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from loguru import logger

from app.models.enums import AgentRole
from app.models.schemas import AgentMessage


class CommunicationBus:
    def __init__(self) -> None:
        self._subscribers: dict[AgentRole, list[Callable]] = {}
        self._history: list[AgentMessage] = []
        self._max_history = 1000

    def subscribe(self, role: AgentRole, callback: Callable) -> None:
        self._subscribers.setdefault(role, []).append(callback)

    async def send(self, message: AgentMessage) -> None:
        self._history.append(message)
        if len(self._history) > self._max_history:
            self._history = self._history[-self._max_history:]

        if message.recipient_role:
            for cb in self._subscribers.get(message.recipient_role, []):
                try:
                    r = cb(message)
                    if hasattr(r, "__await__"):
                        await r
                except Exception as e:
                    logger.error(f"Bus delivery error: {e}")
        else:
            for role, cbs in self._subscribers.items():
                if role == message.sender_role:
                    continue
                for cb in cbs:
                    try:
                        r = cb(message)
                        if hasattr(r, "__await__"):
                            await r
                    except Exception as e:
                        logger.error(f"Bus broadcast error: {e}")

    async def send_status_update(self, sender: AgentRole, workflow_id: str, task_id: str, status: str, details: str | None = None) -> None:
        msg = AgentMessage(sender_role=sender, recipient_role=AgentRole.ORCHESTRATOR, workflow_id=workflow_id, task_id=task_id, content=details or status, message_type="status", metadata={"status": status})
        await self.send(msg)

    def get_history(self, workflow_id: str | None = None, role: AgentRole | None = None, limit: int = 50) -> list[AgentMessage]:
        msgs = self._history
        if workflow_id:
            msgs = [m for m in msgs if m.workflow_id == workflow_id]
        if role:
            msgs = [m for m in msgs if m.sender_role == role or m.recipient_role == role]
        return msgs[-limit:]

    def reset(self) -> None:
        self._history.clear()
        self._subscribers.clear()


_bus_instance: CommunicationBus | None = None

def get_communication_bus() -> CommunicationBus:
    global _bus_instance
    if _bus_instance is None:
        _bus_instance = CommunicationBus()
    return _bus_instance