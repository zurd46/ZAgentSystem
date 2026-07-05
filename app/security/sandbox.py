"""Sichere Ausführung von Shell-Kommandos für Phase 2 (git/gh/pytest …).

Schutzschichten (Defense-in-Depth):
1. Globaler Schalter ``ENABLE_COMMAND_EXECUTION`` – Standard AUS.
2. **Allowlist**: nur explizit erlaubte Programme (``COMMAND_ALLOWLIST``).
3. **Kein Shell**: Ausführung via Argument-Liste (kein ``shell=True``) → keine
   Shell-Injection über ``;`` / ``&&`` / Backticks.
4. **Approval-Gate**: bei ``REQUIRE_ACTION_APPROVAL`` erst nach Admin-Freigabe.
5. **CWD-Confinement**: läuft nur im Workspace-Verzeichnis des Workflows.
6. **Timeout** + vollständiges **Audit** jeder Ausführung.

WICHTIG: Das ist Prozess-Level-Härtung, KEINE echte Isolation – der Prozess
kann weiterhin Netzwerk/Dateisystem außerhalb des CWD sehen. Für echte Isolation
das Kommando in einem gesperrten Container/VM ausführen. Diese Schicht macht die
Ausführung *kontrolliert und nachvollziehbar*, nicht unangreifbar.
"""

from __future__ import annotations

import asyncio
import subprocess
from pathlib import Path
from typing import Any

from loguru import logger

from app.config import settings
from app.observability.audit import audit
from app.security.approval import ApprovalRequired, get_approval_store


class CommandError(RuntimeError):
    """Basisfehler für die Command-Sandbox."""


class CommandNotAllowed(CommandError):
    """Das Kommando ist deaktiviert oder nicht auf der Allowlist."""


def _resolve_cwd(workflow_id: str, subdir: str | None) -> Path:
    """Confined-CWD innerhalb des Workspace des Workflows bestimmen."""
    from app.workspace import get_workspace

    root = get_workspace().workflow_dir(workflow_id)
    root.mkdir(parents=True, exist_ok=True)
    if not subdir:
        return root
    target = (root / subdir).resolve()
    try:
        target.relative_to(root.resolve())
    except ValueError as exc:
        raise CommandNotAllowed(f"Arbeitsverzeichnis außerhalb des Workspace: {subdir}") from exc
    target.mkdir(parents=True, exist_ok=True)
    return target


async def run_command(
    command: list[str],
    *,
    workflow_id: str,
    cwd_subdir: str | None = None,
    approval_id: str | None = None,
    timeout: int | None = None,
) -> dict[str, Any]:
    """Ein erlaubtes Kommando kontrolliert ausführen.

    Wirft ``CommandNotAllowed`` (deaktiviert / nicht auf Allowlist) oder
    ``ApprovalRequired`` (Freigabe fehlt – ``exc.action_id`` an den Admin geben).
    Gibt bei Erfolg ``{returncode, stdout, stderr, command, cwd}`` zurück.
    """
    if not isinstance(command, list) or not command or not all(isinstance(c, str) for c in command):
        raise CommandNotAllowed("Kommando muss eine nicht-leere Liste von Strings sein.")

    exe = command[0]

    # 1) Globaler Schalter
    if not getattr(settings, "enable_command_execution", False):
        audit("command.blocked", outcome="denied", target=exe, detail={"reason": "disabled"})
        raise CommandNotAllowed("Command-Execution ist deaktiviert (ENABLE_COMMAND_EXECUTION=false).")

    # 2) Allowlist
    allowlist = set(getattr(settings, "command_allowlist", []) or [])
    if exe not in allowlist:
        audit("command.blocked", outcome="denied", target=exe, detail={"reason": "not_allowlisted"})
        raise CommandNotAllowed(f"'{exe}' ist nicht auf der Command-Allowlist.")

    # 3) Approval-Gate
    if getattr(settings, "require_action_approval", True):
        store = get_approval_store()
        if approval_id is None:
            aid = store.request("command", {"command": command, "workflow_id": workflow_id})
            audit("command.pending", outcome="pending", target=exe, detail={"action_id": aid})
            raise ApprovalRequired(aid)
        if not store.is_approved(approval_id):
            raise ApprovalRequired(approval_id)

    # 4) Confined CWD
    cwd = _resolve_cwd(workflow_id, cwd_subdir)
    to = int(timeout if timeout is not None else getattr(settings, "command_timeout_seconds", 120))

    logger.info(f"[sandbox] Führe aus: {' '.join(command)} (cwd={cwd}, timeout={to}s)")
    try:
        # subprocess.run in Threadpool -> plattformunabhängig (der Windows-
        # Selector-Loop unterstützt asyncio-Subprozesse nicht). Kein shell=True.
        proc = await asyncio.to_thread(
            subprocess.run,
            command,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            timeout=to,
            check=False,
        )
    except subprocess.TimeoutExpired:
        audit("command.exec", outcome="timeout", target=exe, detail={"command": command})
        raise CommandError(f"Kommando-Timeout nach {to}s: {' '.join(command)}") from None
    except FileNotFoundError as exc:
        audit("command.exec", outcome="not_found", target=exe)
        raise CommandError(f"Programm nicht gefunden: {exe}") from exc

    outcome = "success" if proc.returncode == 0 else "failure"
    audit(
        "command.exec",
        outcome=outcome,
        target=exe,
        detail={"command": command, "returncode": proc.returncode, "workflow_id": workflow_id},
    )
    return {
        "returncode": proc.returncode,
        "stdout": proc.stdout[-10000:] if proc.stdout else "",
        "stderr": proc.stderr[-10000:] if proc.stderr else "",
        "command": command,
        "cwd": str(cwd),
    }
