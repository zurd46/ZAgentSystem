"""Führt einen kompletten Workflow durch den Orchestrator + alle Agenten aus.

Nutzt die echten, in .env konfigurierten LLMs (LM Studio) und die laufende
Postgres+pgvector-DB. Voraussetzung: gültiger LMSTUDIO_API_KEY-Token, die
Modelle sind in LM Studio geladen, und die DB läuft.

    python scripts/run_workflow.py
    python scripts/run_workflow.py --title "..." --description "..."
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from loguru import logger  # noqa: E402

from app.models.schemas import WorkflowRequest  # noqa: E402
from app.orchestration.orchestrator import get_orchestrator  # noqa: E402
from app.orchestration.workflow import get_workflow_manager  # noqa: E402


async def main() -> int:
    parser = argparse.ArgumentParser(description="Kompletter ZAgent-Workflow-Lauf")
    parser.add_argument("--title", default="Todo-App mit Authentifizierung")
    parser.add_argument(
        "--description",
        default=(
            "Eine kleine Web-App, mit der Nutzer sich registrieren/einloggen und "
            "persönliche Todo-Listen verwalten können (CRUD). REST-API-Backend, "
            "einfaches Frontend, persistente Speicherung."
        ),
    )
    parser.add_argument("--context", default="Kleines Team, Python/FastAPI + React, Docker.")
    args = parser.parse_args()

    request = WorkflowRequest(
        title=args.title,
        description=args.description,
        context=args.context,
        requirements=["Registrierung/Login", "Todo CRUD", "REST-API", "Persistenz"],
    )

    orchestrator = get_orchestrator()
    workflow = await orchestrator.start_workflow(request)
    wid = workflow.workflow_id
    manager = get_workflow_manager()

    # start_workflow läuft im Hintergrund -> hier auf Abschluss pollen, damit der
    # Event-Loop lebt und der Hintergrund-Task tatsächlich durchläuft.
    print(f"\nWorkflow {wid} gestartet – warte auf Abschluss (Hintergrund-Ausführung) ...")
    terminal = {"completed", "failed", "cancelled"}
    last = -1
    for _ in range(600):  # max ~50 min bei 5s-Intervall
        await asyncio.sleep(5)
        wf = await manager.get_workflow(wid)
        if wf is None:
            continue
        workflow = wf
        done = sum(1 for t in wf.tasks if t.state.value in ("completed", "failed"))
        if done != last or wf.state.value in terminal:
            print(f"  … {wf.state.value}: {done}/{len(wf.tasks)} Tasks fertig")
            last = done
        if wf.state.value in terminal:
            break

    print("\n" + "═" * 70)
    print(f"WORKFLOW: {workflow.title}")
    print(f"Status:   {workflow.state.value}")
    print(f"Tasks:    {len(workflow.tasks)}")
    print("═" * 70)

    for t in workflow.tasks:
        role = t.assigned_role.value if t.assigned_role else "-"
        # Kurzer Ergebnis-Ausschnitt
        snippet = ""
        for v in (t.output_data or {}).values():
            if isinstance(v, str) and len(v) > 20:
                snippet = v.strip().replace("\n", " ")[:110]
                break
        mark = {"completed": "✓", "failed": "✗"}.get(t.state.value, "•")
        print(f"{mark} [{role:13}] {t.title[:40]:40} → {t.state.value}")
        if snippet:
            print(f"    {snippet}...")

    ok = sum(1 for t in workflow.tasks if t.state.value == "completed")
    print("═" * 70)
    print(f"Ergebnis: {ok}/{len(workflow.tasks)} Tasks erfolgreich")
    return 0 if workflow.state.value == "completed" else 1


if __name__ == "__main__":
    # Windows: psycopg3-async braucht den Selector-Loop (nicht Proactor).
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    logger.remove()
    logger.add(sys.stderr, level="INFO")
    sys.exit(asyncio.run(main()))
