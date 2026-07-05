"""Arq-Worker-Prozess: führt Workflow-Jobs aus der Redis-Queue aus.

Start (nur bei WORKFLOW_BACKEND=queue nötig):
    arq app.worker.WorkerSettings

Der Worker führt dieselbe Orchestrator-Logik aus wie der In-Process-Pfad – nur
in einem separaten Prozess, sodass mehrere Worker/Instanzen horizontal skalieren.
Geteilter Zustand liegt in Postgres (Workflows) und Redis (Bus-History).
"""

from __future__ import annotations

import asyncio
import sys
from typing import Any

# Windows: Selector-Event-Loop (psycopg3/pgvector), analog zu app/main.py.
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

from loguru import logger  # noqa: E402

from app.config import settings  # noqa: E402
from app.logging_config import configure_logging  # noqa: E402

configure_logging()


async def run_workflow_task(ctx: dict[str, Any], workflow_id: str) -> None:
    """Arq-Job: einen Workflow vollständig ausführen."""
    from app.orchestration.orchestrator import get_orchestrator

    logger.info(f"[worker] Workflow {workflow_id[:8]} übernommen")
    await get_orchestrator().run_workflow_now(workflow_id)
    logger.info(f"[worker] Workflow {workflow_id[:8]} fertig")


async def _startup(ctx: dict[str, Any]) -> None:
    from app.agents import AgentRegistry
    from app.rag.engine import get_rag_engine

    try:
        await get_rag_engine().initialize()
        logger.info("[worker] RAG initialisiert")
    except Exception as exc:  # noqa: BLE001
        logger.warning(f"[worker] RAG nicht initialisiert (degraded): {exc}")
    AgentRegistry.initialize()
    logger.info(f"[worker] bereit ({len(AgentRegistry.list_agents())} Agenten)")


def _redis_settings() -> Any:
    from arq.connections import RedisSettings

    return RedisSettings.from_dsn(settings.redis_url)


class WorkerSettings:
    """Arq-Worker-Konfiguration."""

    functions = [run_workflow_task]
    on_startup = _startup
    redis_settings = _redis_settings()
    # Ein Workflow durchläuft viele Tasks/Level – großzügiges Job-Timeout.
    job_timeout = 3600
    max_jobs = 10
