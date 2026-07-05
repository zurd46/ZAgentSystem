"""Asynchronous communication bus for inter-agent messaging."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from loguru import logger

from app.models.enums import AgentRole
from app.models.schemas import AgentMessage


class CommunicationBus:
    """
    Central message bus that enables agents to communicate asynchronously.

    Supports:
    - Direct messaging between agents
    - Broadcast to all agents
    - Role-based subscriptions
    - Message queuing for async processing
    """

    def __init__(self) -> None:
        self._subscribers: dict[AgentRole, list[Callable[[AgentMessage], Any]]] = {}
        self._message_history: list[AgentMessage] = []
        self._max_history: int = 1000

    def subscribe(self, role: AgentRole, callback: Callable[[AgentMessage], Any]) -> None:
        """Register a callback for messages addressed to a specific role."""
        if role not in self._subscribers:
            self._subscribers[role] = []
        self._subscribers[role].append(callback)
        logger.debug(f"Subscribed callback for role '{role.value}'")

    def unsubscribe(self, role: AgentRole, callback: Callable[[AgentMessage], Any]) -> None:
        """Remove a previously registered callback."""
        if role in self._subscribers:
            self._subscribers[role] = [
                cb for cb in self._subscribers[role] if cb is not callback
            ]
            logger.debug(f"Unsubscribed callback for role '{role.value}'")

    async def send(self, message: AgentMessage) -> None:
        """
        Send a message to the appropriate recipient(s).

        - If recipient_role is set → deliver to that specific agent
        - If recipient_role is None → broadcast to all subscribers
        """
        self._message_history.append(message)
        if len(self._message_history) > self._max_history:
            self._message_history = self._message_history[-self._max_history:]

        logger.debug(
            f"Bus: {message.sender_role.value} -> "
            f"{message.recipient_role.value if message.recipient_role else 'ALL'}: "
            f"{message.content[:80]}..."
        )

        if message.recipient_role:
            # Direct message
            callbacks = self._subscribers.get(message.recipient_role, [])
            for cb in callbacks:
                try:
                    await cb(message) if hasattr(cb, "__await__") else cb(message)
                except Exception as exc:
                    logger.error(
                        f"Error delivering message to {message.recipient_role.value}: {exc}"
                    )
        else:
            # Broadcast to all
            for role, callbacks in self._subscribers.items():
                if role == message.sender_role:
                    continue  # Don't send back to sender
                for cb in callbacks:
                    try:
                        await cb(message) if hasattr(cb, "__await__") else cb(message)
                    except Exception as exc:
                        logger.error(f"Error broadcasting to {role.value}: {exc}")

    async def send_status_update(
        self,
        sender: AgentRole,
        workflow_id: str,
        task_id: str,
        status: str,
        details: str | None = None,
    ) -> None:
        """Convenience: send a status update message (usually to orchestrator)."""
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
        """Get recent message history, optionally filtered."""
        messages = self._message_history

        if workflow_id:
            messages = [m for m in messages if m.workflow_id == workflow_id]
        if role:
            messages = [m for m in messages if m.sender_role == role or m.recipient_role == role]

        return messages[-limit:]


# Global singleton
communication_bus = CommunicationBus()


def get_communication_bus() -> CommunicationBus:
    """Get the global communication bus instance."""
    return communication_bus