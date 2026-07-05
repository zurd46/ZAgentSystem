"""Persistenz für Workflows (PostgreSQL) mit robustem Fallback.

Speichert jeden Workflow als JSON-Blob (Pydantic-Serialisierung) in einer
Tabelle ``workflows``. Alle Operationen sind *best-effort*: Ist keine DB
erreichbar, liefern sie neutrale Werte (None/[]/False) statt zu werfen –
der WorkflowManager arbeitet dann rein in-memory weiter (degraded).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from loguru import logger
from sqlalchemy import JSON, DateTime, String, delete, select
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.db.connection import Base, db_manager


class WorkflowRecord(Base):
    """Ein persistierter Workflow (kompletter Zustand als JSON)."""

    __tablename__ = "workflows"

    workflow_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    title: Mapped[str] = mapped_column(String(500), default="")
    state: Mapped[str] = mapped_column(String(50), default="created", index=True)
    data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class WorkflowRepository:
    """DB-gestützte Workflow-Ablage; degradiert lautlos ohne DB."""

    def __init__(self) -> None:
        self._table_ready = False

    def _ensure(self) -> bool:
        """Engine + Tabelle lazy anlegen. False, wenn keine DB verfügbar."""
        if self._table_ready:
            return True
        try:
            db_manager.initialize()
            Base.metadata.create_all(db_manager.engine)
            self._table_ready = True
            logger.info("  ✓ Workflow-Persistenz aktiv (Tabelle 'workflows')")
            return True
        except Exception as exc:
            logger.warning(f"Workflow-Persistenz nicht verfügbar – in-memory Fallback: {exc}")
            return False

    async def save(self, workflow_id: str, title: str, state: str, data: dict[str, Any]) -> bool:
        """Workflow anlegen oder aktualisieren (Upsert)."""
        if not self._ensure():
            return False
        try:
            async with db_manager.get_session() as session:
                rec = session.get(WorkflowRecord, workflow_id)
                if rec is None:
                    session.add(
                        WorkflowRecord(
                            workflow_id=workflow_id, title=title, state=state, data=data
                        )
                    )
                else:
                    rec.title = title
                    rec.state = state
                    rec.data = data
            return True
        except Exception as exc:
            logger.warning(f"Workflow {workflow_id[:8]} speichern fehlgeschlagen: {exc}")
            return False

    async def get(self, workflow_id: str) -> dict[str, Any] | None:
        if not self._ensure():
            return None
        try:
            async with db_manager.get_session() as session:
                rec = session.get(WorkflowRecord, workflow_id)
                return dict(rec.data) if rec else None
        except Exception as exc:
            logger.warning(f"Workflow {workflow_id[:8]} laden fehlgeschlagen: {exc}")
            return None

    async def all(self) -> list[dict[str, Any]]:
        if not self._ensure():
            return []
        try:
            async with db_manager.get_session() as session:
                rows = session.execute(select(WorkflowRecord)).scalars().all()
                return [dict(r.data) for r in rows]
        except Exception as exc:
            logger.warning(f"Workflows laden fehlgeschlagen: {exc}")
            return []

    async def delete_all(self) -> int:
        if not self._ensure():
            return 0
        try:
            async with db_manager.get_session() as session:
                result = session.execute(delete(WorkflowRecord))
            return int(result.rowcount or 0)
        except Exception as exc:
            logger.warning(f"Workflows löschen fehlgeschlagen: {exc}")
            return 0


_repo_instance: WorkflowRepository | None = None


def get_workflow_repository() -> WorkflowRepository:
    """Prozessweiter Singleton des Workflow-Repositories."""
    global _repo_instance
    if _repo_instance is None:
        _repo_instance = WorkflowRepository()
    return _repo_instance
