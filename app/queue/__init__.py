"""Queue-Backend (Arq/Redis) für horizontal skalierbare Workflow-Ausführung.

Optional: nur aktiv bei ``WORKFLOW_BACKEND=queue``. Alle Redis-Imports sind
lazy, damit der Default-Betrieb (``inprocess``) ohne Redis/Arq läuft.
"""

from app.queue.redis_queue import enqueue_workflow, get_redis, queue_enabled

__all__ = ["enqueue_workflow", "get_redis", "queue_enabled"]
