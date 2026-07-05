"""Asynchroner Communication Bus für Agenten-Kommunikation."""

from __future__ import annotations

import json
from collections.abc import Callable

from loguru import logger

from app.models.enums import AgentRole
from app.models.schemas import AgentMessage

# Redis-Key für die prozessübergreifende Nachrichten-History (Queue-Backend).
_REDIS_HISTORY_KEY = "zagent:bus:history"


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
        await self._persist_to_redis(message)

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
        return self._filter(self._history, workflow_id, role, limit)

    async def get_history_async(
        self, workflow_id: str | None = None, role: AgentRole | None = None, limit: int = 50
    ) -> list[AgentMessage]:
        """History abrufen – im Queue-Backend aus Redis (prozessübergreifend),
        sonst aus dem lokalen In-Memory-Puffer."""
        from app.queue.redis_queue import queue_enabled

        if queue_enabled():
            try:
                from app.queue.redis_queue import get_redis

                r = await get_redis()
                if r is not None:
                    raw = await r.lrange(_REDIS_HISTORY_KEY, 0, self._max_history - 1)
                    # lpush -> neueste zuerst; wieder chronologisch ordnen.
                    msgs = [AgentMessage.model_validate(json.loads(x)) for x in reversed(raw)]
                    return self._filter(msgs, workflow_id, role, limit)
            except Exception as exc:  # noqa: BLE001
                logger.debug(f"Bus-History aus Redis fehlgeschlagen: {exc}")
        return self._filter(self._history, workflow_id, role, limit)

    async def _persist_to_redis(self, message: AgentMessage) -> None:
        """History best-effort nach Redis spiegeln (nur Queue-Backend)."""
        from app.queue.redis_queue import queue_enabled

        if not queue_enabled():
            return
        try:
            from app.queue.redis_queue import get_redis

            r = await get_redis()
            if r is None:
                return
            await r.lpush(_REDIS_HISTORY_KEY, json.dumps(message.model_dump(mode="json")))
            await r.ltrim(_REDIS_HISTORY_KEY, 0, self._max_history - 1)
        except Exception as exc:  # noqa: BLE001
            logger.debug(f"Bus-History nach Redis fehlgeschlagen: {exc}")

    @staticmethod
    def _filter(
        msgs: list[AgentMessage], workflow_id: str | None, role: AgentRole | None, limit: int
    ) -> list[AgentMessage]:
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