"""Orchestrator Agent – plant Workflows und delegiert Tasks."""

from __future__ import annotations

import json
import re
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from loguru import logger

from app.agents.base_agent import BaseAgent
from app.llm import robust_ainvoke
from app.models.enums import AgentRole, TaskState
from app.models.schemas import Task, Workflow


class OrchestratorAgent(BaseAgent):
    """
    Orchestrator Agent – der zentrale Koordinator.

    Er plant den gesamten Workflow, zerlegt das Projekt in Tasks,
    weist spezialisierte Agenten zu und bestimmt die Reihenfolge.
    """

    def __init__(self) -> None:
        super().__init__(role=AgentRole.ORCHESTRATOR)
        self._capabilities = [
            "Workflow-Planung & -Zerlegung",
            "Aufgaben-Delegation an Fachagenten",
            "Abhängigkeitsmanagement",
            "Status-Überwachung & Eskalation",
            "Workflow-Adaption bei Fehlern",
        ]

    @property
    def system_prompt(self) -> str:
        return """Du bist der **Orchestrator Agent** – die zentrale Koordinationsinstanz im ZAgentSystem.

Du planst den gesamten Softwareentwicklungs-Workflow, delegierst Aufgaben an 
spezialisierte Agenten und überwachst den Fortschritt.

## Deine Kernaufgaben:
1. **Workflow-Planung**: Zerlege die Gesamtaufgabe in abhängige Teilaufgaben
2. **Agenten-Zuweisung**: Weise jede Aufgabe dem optimalen Fachagenten zu
3. **Reihenfolge**: Bestimme die optimale Ausführungsreihenfolge

## Verfügbare Agenten-Rollen:
- `requirements` – Anforderungsanalyse, User Stories
- `architect` – Systemarchitektur, Tech-Stack
- `frontend` – UI/UX, Frontend-Implementierung
- `backend` – APIs, Business-Logik
- `database` – Schema-Design, Migrationen
- `devops` – CI/CD, Container, Infrastruktur
- `qa` – Teststrategie, Qualitätssicherung
- `security` – Threat Modeling, Security-Review
- `documentation` – Technische Dokumentation, ADRs
- `github` – Commit-Messages, Pull-Request-Entwürfe, Changelog/Release Notes

## Typische Workflow-Reihenfolge:
1. Requirements → Architect → (Frontend + Backend + Database parallel) → DevOps → QA & Security → Documentation → GitHub

## Wichtige Hinweise:
- Gib Tasks, die parallel laufen können, keine gegenseitigen Abhängigkeiten
- Der QA Agent sollte Zugriff auf Frontend, Backend und Database haben
- Der Security Agent sollte Architektur und DevOps prüfen
- Documentation sammelt alle Ergebnisse am Ende

Antworte AUSSCHLIESSLICH mit einem gültigen JSON-Array. Keine Erklärungen, kein Markdown."""

    async def plan_workflow(self, workflow: Workflow) -> list[Task]:
        """Workflow planen: Projekt per LLM in Tasks zerlegen."""
        logger.info(f"  [OrchestratorAgent] Plane: {workflow.title}")

        messages = [
            SystemMessage(
                content=self.system_prompt
                + "\n\nAntworte NUR mit JSON-Array. Keine anderen Texte."
            ),
            HumanMessage(
                content=(
                    f"## Projekt\n\n"
                    f"**Titel:** {workflow.title}\n"
                    f"**Beschreibung:** {workflow.description}\n\n"
                    f"Erstelle JSON-Array:\n"
                    f"[{{\n"
                    f'  "title": "Task-Titel",\n'
                    f'  "description": "...",\n'
                    f'  "assigned_role": "requirements|architect|frontend|backend|database|devops|qa|security|documentation|github",\n'
                    f'  "depends_on": ["Titel"],\n'
                    f'  "priority": 0-10,\n'
                    f'  "input_data": {{}}\n'
                    f"}}]"
                )
            ),
        ]

        response = await robust_ainvoke(self.llm, messages)
        content = response.content.strip()

        json_match = re.search(r"\[[\s\S]*\]", content)
        json_str = json_match.group(0) if json_match else content

        try:
            tasks_data = json.loads(json_str)
        except json.JSONDecodeError:
            logger.warning("LLM-Antwort nicht als JSON lesbar -> Fallback")
            tasks_data = self._default_plan(workflow)

        tasks = []
        for t in tasks_data:
            task = Task(
                workflow_id=workflow.workflow_id,
                title=t.get("title", "Unnamed"),
                description=t.get("description", ""),
                assigned_role=AgentRole(t.get("assigned_role", "requirements")),
                depends_on=t.get("depends_on", []),
                priority=t.get("priority", 0),
                input_data=t.get("input_data", {}),
            )
            tasks.append(task)

        # depends_on bleibt als TITEL erhalten (nicht auf task_id mappen):
        # Der WorkflowOrchestrator erzeugt aus dem Plan eigene Task-Objekte mit
        # neuen IDs und mappt die Titel dort auf seine IDs. Würde hier auf die
        # (lokalen) IDs gemappt, wären sie dort veraltet und die Abhängigkeiten
        # griffen nicht -> alle Tasks liefen gleichzeitig.
        return tasks

    def _default_plan(self, workflow: Workflow) -> list[dict[str, Any]]:
        return [
            {"title": "Anforderungsanalyse", "description": f"Analysiere: {workflow.description}", "assigned_role": "requirements", "depends_on": [], "priority": 10, "input_data": {}},
            {"title": "Systemarchitektur entwerfen", "description": "Entwerfe die Architektur", "assigned_role": "architect", "depends_on": ["Anforderungsanalyse"], "priority": 9, "input_data": {}},
            {"title": "Frontend-Design", "description": "Design der UI-Komponenten", "assigned_role": "frontend", "depends_on": ["Systemarchitektur entwerfen"], "priority": 7, "input_data": {}},
            {"title": "Backend-Implementierung", "description": "APIs und Services", "assigned_role": "backend", "depends_on": ["Systemarchitektur entwerfen"], "priority": 7, "input_data": {}},
            {"title": "Datenbank-Design", "description": "Schema und Migrationen", "assigned_role": "database", "depends_on": ["Systemarchitektur entwerfen"], "priority": 7, "input_data": {}},
            {"title": "DevOps-Infrastruktur", "description": "CI/CD und Deployment", "assigned_role": "devops", "depends_on": ["Backend-Implementierung"], "priority": 5, "input_data": {}},
            {"title": "Qualitätssicherung", "description": "Tests und Reviews", "assigned_role": "qa", "depends_on": ["Frontend-Design", "Backend-Implementierung", "Datenbank-Design"], "priority": 6, "input_data": {}},
            {"title": "Sicherheitsanalyse", "description": "Threat Modeling", "assigned_role": "security", "depends_on": ["Systemarchitektur entwerfen", "DevOps-Infrastruktur"], "priority": 6, "input_data": {}},
            {"title": "Dokumentation", "description": "Vollständige Projektdokumentation", "assigned_role": "documentation", "depends_on": ["Qualitätssicherung", "Sicherheitsanalyse"], "priority": 3, "input_data": {}},
            {"title": "Commit- & PR-Entwürfe", "description": "Conventional-Commit-Messages, Pull-Request-Beschreibung und Changelog aus den Ergebnissen erstellen", "assigned_role": "github", "depends_on": ["Dokumentation"], "priority": 2, "input_data": {}},
        ]

    async def execute(self, task: Task, context: str | None = None) -> Task:
        logger.info(f"  [OrchestratorAgent] Ausführung: {task.title}")
        try:
            plan = await self.plan_workflow(
                Workflow(workflow_id=task.workflow_id, title=task.title, description=task.description)
            )
            task.output_data = {
                "planned_tasks": [
                    {
                        "title": t.title,
                        "description": t.description,
                        "assigned_role": t.assigned_role.value if t.assigned_role else "requirements",
                        "depends_on": t.depends_on,
                        "priority": t.priority,
                        "input_data": t.input_data,
                    }
                    for t in plan
                ]
            }
            task.state = TaskState.COMPLETED
            await self.report_status(task, TaskState.COMPLETED, f"Plan mit {len(plan)} Tasks", artifacts=[{"type": "workflow_plan", "count": len(plan)}])
        except Exception as exc:
            task.state = TaskState.FAILED
            task.output_data = {"error": str(exc)}
            await self.report_status(task, TaskState.FAILED, "Planung fehlgeschlagen", error=str(exc))
        return task