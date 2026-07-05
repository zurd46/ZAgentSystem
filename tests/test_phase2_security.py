"""Tests für Phase-2-Sicherheit: Workspace-Guards, Command-Sandbox, Approval-Gate,
sowie das Queue-Backend-Flag."""

from __future__ import annotations

import sys

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app
from app.security.approval import ApprovalRequired, get_approval_store
from app.security.sandbox import CommandNotAllowed, run_command
from app.workspace.writer import CodeWorkspace

client = TestClient(app)
AUTH = {settings.api_key_header: settings.api_key}


# ── Workspace-Guards ──────────────────────────────────────────────────────


def test_writer_blocks_binary_extension(tmp_path) -> None:
    ws = CodeWorkspace(base_dir=str(tmp_path))
    written = ws.write_files("wf1", [("app.py", "print('ok')"), ("malware.exe", "MZ...")])
    assert written == ["app.py"]


def test_writer_blocks_path_traversal(tmp_path) -> None:
    ws = CodeWorkspace(base_dir=str(tmp_path))
    written = ws.write_files("wf1", [("../escape.txt", "x"), ("ok.txt", "y")])
    assert written == ["ok.txt"]


def test_writer_enforces_size_limit(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(settings, "max_generated_file_bytes", 10)
    ws = CodeWorkspace(base_dir=str(tmp_path))
    written = ws.write_files("wf1", [("big.txt", "x" * 50), ("small.txt", "hi")])
    assert written == ["small.txt"]


def test_writer_enforces_file_count(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(settings, "max_generated_files", 1)
    ws = CodeWorkspace(base_dir=str(tmp_path))
    written = ws.write_files("wf1", [("a.txt", "1"), ("b.txt", "2")])
    assert len(written) == 1


# ── Command-Sandbox ───────────────────────────────────────────────────────


async def test_command_disabled_by_default() -> None:
    with pytest.raises(CommandNotAllowed):
        await run_command(["git", "status"], workflow_id="wf1")


async def test_command_not_on_allowlist(monkeypatch) -> None:
    monkeypatch.setattr(settings, "enable_command_execution", True)
    monkeypatch.setattr(settings, "require_action_approval", False)
    with pytest.raises(CommandNotAllowed):
        await run_command(["rm", "-rf", "/"], workflow_id="wf1")


async def test_command_requires_approval(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(settings, "enable_command_execution", True)
    monkeypatch.setattr(settings, "require_action_approval", True)
    monkeypatch.setattr(settings, "command_allowlist", [sys.executable])
    monkeypatch.setattr(settings, "generated_code_dir", str(tmp_path))
    monkeypatch.setattr("app.workspace.writer._workspace", None)
    get_approval_store().reset()

    with pytest.raises(ApprovalRequired) as exc:
        await run_command([sys.executable, "-c", "print('hi')"], workflow_id="wf1")
    action_id = exc.value.action_id

    # Noch nicht freigegeben -> weiterhin ApprovalRequired
    with pytest.raises(ApprovalRequired):
        await run_command(
            [sys.executable, "-c", "print('hi')"], workflow_id="wf1", approval_id=action_id
        )

    # Freigeben -> läuft durch
    get_approval_store().approve(action_id)
    result = await run_command(
        [sys.executable, "-c", "print('hi')"], workflow_id="wf1", approval_id=action_id
    )
    assert result["returncode"] == 0
    assert "hi" in result["stdout"]


async def test_command_runs_without_approval(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(settings, "enable_command_execution", True)
    monkeypatch.setattr(settings, "require_action_approval", False)
    monkeypatch.setattr(settings, "command_allowlist", [sys.executable])
    monkeypatch.setattr(settings, "generated_code_dir", str(tmp_path))
    monkeypatch.setattr("app.workspace.writer._workspace", None)
    result = await run_command(
        [sys.executable, "-c", "print(2 + 3)"], workflow_id="wf1"
    )
    assert result["returncode"] == 0
    assert "5" in result["stdout"]


# ── Approval-Store & Admin-Endpoints ──────────────────────────────────────


def test_approval_store_lifecycle() -> None:
    store = get_approval_store()
    store.reset()
    aid = store.request("command", {"command": ["git", "status"]})
    assert store.is_approved(aid) is False
    assert store.approve(aid) is not None
    assert store.is_approved(aid) is True
    # Bereits entschieden -> erneutes Entscheiden schlägt fehl
    assert store.reject(aid) is None


def test_admin_approval_endpoints() -> None:
    store = get_approval_store()
    store.reset()
    aid = store.request("command", {"command": ["git", "push"]})

    listed = client.get("/admin/approvals", headers=AUTH)
    assert listed.status_code == 200
    assert listed.json()["count"] == 1

    approved = client.post(f"/admin/approvals/{aid}/approve", headers=AUTH)
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"

    # Unbekannte ID -> 404
    assert client.post("/admin/approvals/act_unknown/approve", headers=AUTH).status_code == 404

    # Approval-Endpoints erfordern Admin-Key
    assert client.get("/admin/approvals").status_code == 401


# ── Queue-Backend-Flag ────────────────────────────────────────────────────


def test_queue_disabled_by_default() -> None:
    from app.queue.redis_queue import queue_enabled

    assert queue_enabled() is False


async def test_bus_history_async_inprocess() -> None:
    from app.communication.bus import get_communication_bus

    msgs = await get_communication_bus().get_history_async()
    assert isinstance(msgs, list)
