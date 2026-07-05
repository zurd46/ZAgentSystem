"""Tests für Workflow-Persistenz und Hintergrund-Ausführung."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, patch

import pytest

from app.models.enums import WorkflowState
from app.models.schemas import Workflow, WorkflowRequest
from app.orchestration.workflow import WorkflowManager


def _mock_repo() -> AsyncMock:
    repo = AsyncMock()
    repo.all = AsyncMock(return_value=[])
    repo.get = AsyncMock(return_value=None)
    repo.save = AsyncMock(return_value=True)
    repo.delete_all = AsyncMock(return_value=0)
    return repo


def _request() -> WorkflowRequest:
    return WorkflowRequest(title="Testprojekt", description="Ein Workflow zum Testen der Persistenz")


# ── Persistenz (write-through) ──


@pytest.mark.asyncio
async def test_manager_persists_on_create_and_update() -> None:
    wm = WorkflowManager()
    wm._repo = _mock_repo()

    wf = await wm.create_workflow(_request())
    wm._repo.save.assert_awaited()  # beim Anlegen persistiert

    wm._repo.save.reset_mock()
    await wm.update_workflow_state(wf.workflow_id, WorkflowState.IN_PROGRESS)
    wm._repo.save.assert_awaited()  # bei jeder Zustandsänderung persistiert


@pytest.mark.asyncio
async def test_manager_loads_from_repo_on_first_use() -> None:
    persisted = Workflow(title="Geladen", description="Aus der DB rekonstruierter Workflow")
    wm = WorkflowManager()
    wm._repo = _mock_repo()
    wm._repo.all = AsyncMock(return_value=[persisted.model_dump(mode="json")])

    got = await wm.get_workflow(persisted.workflow_id)
    assert got is not None
    assert got.title == "Geladen"
    # list_workflows sieht den geladenen Workflow ebenfalls
    all_wf = await wm.list_workflows()
    assert any(s.workflow_id == persisted.workflow_id for s in all_wf)


@pytest.mark.asyncio
async def test_reset_clears_cache_and_db() -> None:
    wm = WorkflowManager()
    wm._repo = _mock_repo()
    await wm.create_workflow(_request())
    await wm.reset()
    wm._repo.delete_all.assert_awaited_once()
    assert await wm.list_workflows() == []


@pytest.mark.asyncio
async def test_repository_degrades_without_db() -> None:
    """Ohne erreichbare DB liefern alle Repo-Operationen neutrale Werte statt Fehler."""
    import app.db.workflow_repository as wr

    with patch.object(wr.db_manager, "initialize", side_effect=RuntimeError("keine DB")):
        repo = wr.WorkflowRepository()
        assert await repo.save("wf1", "T", "created", {"x": 1}) is False
        assert await repo.get("wf1") is None
        assert await repo.all() == []
        assert await repo.delete_all() == 0


# ── Hintergrund-Ausführung ──


@pytest.mark.asyncio
async def test_start_workflow_returns_immediately() -> None:
    from app.orchestration.orchestrator import WorkflowOrchestrator

    orch = WorkflowOrchestrator()
    wm = WorkflowManager()
    wm._repo = _mock_repo()
    wm._loaded = True
    orch._workflow_manager = wm

    ran = asyncio.Event()

    async def fake_run(workflow_id: str, request: WorkflowRequest) -> None:
        ran.set()

    orch._run_workflow = fake_run  # schwere Ausführung durch No-op ersetzen

    wf = await orch.start_workflow(_request())

    # sofortige Rückkehr im Planungsstatus, ohne auf die Ausführung zu warten
    assert wf.state == WorkflowState.PLANNING
    # der Hintergrund-Task wurde geplant und läuft
    await asyncio.wait_for(ran.wait(), timeout=2.0)
