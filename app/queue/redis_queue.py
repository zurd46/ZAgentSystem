"""Arq/Redis-Anbindung: Enqueue von Workflow-Jobs + geteilter Redis-Client.

Alle Verbindungen werden lazy aufgebaut. Ist ``WORKFLOW_BACKEND != queue``,
werden diese Funktionen nie aufgerufen; ``get_redis()`` degradiert bei Fehlern
zu ``None`` (der Aufrufer fällt dann auf in-memory zurück).
"""

from __future__ import annotations

from typing import Any

from loguru import logger

from app.config import settings

_arq_pool: Any = None
_redis_client: Any = None


def queue_enabled() -> bool:
    return (settings.workflow_backend or "").strip().lower() == "queue"


async def get_pool() -> Any:
    """Arq-Pool (zum Enqueuen von Jobs) – lazy erstellt."""
    global _arq_pool
    if _arq_pool is None:
        from arq import create_pool
        from arq.connections import RedisSettings

        _arq_pool = await create_pool(RedisSettings.from_dsn(settings.redis_url))
        logger.info(f"  ✓ Arq-Pool verbunden ({settings.redis_url})")
    return _arq_pool


async def enqueue_workflow(workflow_id: str) -> None:
    """Einen Workflow-Lauf an den Arq-Worker delegieren."""
    pool = await get_pool()
    await pool.enqueue_job("run_workflow_task", workflow_id)
    logger.info(f"  ↳ Workflow {workflow_id[:8]} in Queue eingereiht")


async def get_redis() -> Any:
    """Geteilter async-Redis-Client (für Bus-History u. a.). None bei Fehlern."""
    global _redis_client
    if _redis_client is None:
        try:
            from redis.asyncio import from_url

            _redis_client = from_url(settings.redis_url, decode_responses=True)
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"Redis nicht verfügbar (degraded): {exc}")
            return None
    return _redis_client
