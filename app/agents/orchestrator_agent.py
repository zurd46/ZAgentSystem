"""Orchestrator Agent – plant Workflows und delegiert Tasks an spezialisierte Agenten."""

from __future__ import annotations

import json
import re
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from loguru import logger

from app.agents.base_agent import BaseAgent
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

## Typische Workflow-Reihenfolge:
1. Requirements → Architect → (Frontend + Backend + Database parallel) → DevOps → QA & Security → Documentation

## Wichtige Hinweise:
- Gib Tasks, die parallel laufen können, keine gegenseitigen Abhängigkeiten
- Der QA Agent sollte Zugriff auf Frontend, Backend und Database haben
- Der Security Agent sollte Architektur und DevOps prüfen
- Documentation sammelt alle Ergebnisse am Ende

Antworte AUSSCHLIESSLICH mit einem gültigen JSON-Array. Keine Erklärungen, kein Markdown-Codeblock."""

    async def plan_workflow(self, workflow: Workflow) -> list[Task]:
        """
        Workflow planen: Das Projekt per LLM in einzelne Tasks zerlegen.
        """
        logger.info(f"  [OrchestratorAgent] Plane Workflow: {workflow.title}")

        messages = [
            SystemMessage(
                content=self.system_prompt
                + "\n\nAntworte AUSSCHLIESSLICH mit einem JSON-Array. Keine anderen Texte."
            ),
            HumanMessage(
                content=(
                    f"## Projekt\n\n"
                    f"**Titel:** {workflow.title}\n"
                    f"**Beschreibung:** {workflow.description}\n\n"
                    f"Erstelle einen detaillierten Workflow-Plan als JSON-Array:\n\n"
                    f"[{{\n"
                    f'  "title": "Task-Titel",\n'
                    f'  "description": "Detaillierte Beschreibung",\n'
                    f'  "assigned_role": "requirements|architect|frontend|backend|database|devops|qa|security|documentation",\n'
                    f'  "depends_on": ["Titel des abhängigen Tasks"],\n'
                    f'  "priority": 0-10,\n'
                    f'  "input_data": {{}}\n'
                    f"}}]"
                )
            ),
        ]

        response = await self.llm.ainvoke(messages)
        content = response.content.strip()

        # JSON aus der Antwort extrahieren
        json_match = re.search(r"\[[\s\S]*\]", content)
        if json_match:
            json_str = json_match.group(0)
        else:
            json_str = content

        try:
            tasks_data = json.loads(json_str)
            logger.info(f"  [OrchestratorAgent] LLM hat {len(tasks_data)} Tasks geplant")
        except json.JSONDecodeError:
            logger.warning("  [OrchestratorAgent] LLM-Antwort nicht als JSON lesbar -> Fallback-Plan")
            tasks_data = self._default_plan(workflow)

        tasks = []
        for t in tasks_data:
            task = Task(
                workflow_id=workflow.workflow_id,
                title=t.get("title", "Unnamed Task"),
                description=t.get("description", ""),
                assigned_role=AgentRole(t.get("assigned_role", "requirements")),
                depends_on=t.get("depends_on", []),
                priority=t.get("priority", 0),
                input_data=t.get("input_data", {}),
            )
            tasks.append(task)

        # Abhängigkeiten von Titeln auf task_ids mappen
        title_to_id = {t.title: t.task_id for t in tasks}
        for task in tasks:
            resolved = []
            for dep_title in task.depends_on:
                if dep_title in title_to_id:
                    resolved.append(title_to_id[dep_title])
            task.depends_on = resolved

        return tasks

    def _default_plan(self, workflow: Workflow) -> list[dict[str, Any]]:
        """Fallback-Plan, wenn LLM-JSON-Parsing fehlschlägt."""
        return [
            {
                "title": "Anforderungsanalyse",
                "description": f"Analysiere die Anforderungen: {workflow.description}",
                "assigned_role": "requirements",
                "depends_on": [],
                "priority": 10,
                "input_data": {"project_description": workflow.description},
            },
            {
                "title": "Systemarchitektur entwerfen",
                "description": "Entwerfe die Systemarchitektur basierend auf den Anforderungen",
                "assigned_role": "architect",
                "depends_on": ["Anforderungsanalyse"],
                "priority": 9,
                "input_data": {},
            },
            {
                "title": "Frontend-Design",
                "description": "Design und implementiere die Frontend-Komponenten",
                "assigned_role": "frontend",
                "depends_on": ["Systemarchitektur entwerfen"],
                "priority": 7,
                "input_data": {},
            },
            {
                "title": "Backend-Implementierung",
                "description": "Implementiere die Backend-APIs und Services",
                "assigned_role": "backend",
                "depends_on": ["Systemarchitektur entwerfen"],
                "priority": 7,
                "input_data": {},
            },
            {
                "title": "Datenbank-Design",
                "description": "Erstelle das Datenbank-Schema und Migrationspläne",
                "assigned_role": "database",
                "depends_on": ["Systemarchitektur entwerfen"],
                "priority": 7,
                "input_data": {},
            },
            {
                "title": "DevOps-Infrastruktur",
                "description": "Plane CI/CD und Deployment-Infrastruktur",
                "assigned_role": "devops",
                "depends_on": ["Backend-Implementierung"],
                "priority": 5,
                "input_data": {},
            },
            {
                "title": "Qualitätssicherung",
                "description": "Erstelle Teststrategie und prüfe die Implementierung",
                "assigned_role": "qa",
                "depends_on": ["Frontend-Design", "Backend-Implementierung", "Datenbank-Design"],
                "priority": 6,
                "input_data": {},
            },
            {
                "title": "Sicherheitsanalyse",
                "description": "Führe Threat Modeling und Security Review durch",
                "assigned_role": "security",
                "depends_on": ["Systemarchitektur entwerfen", "DevOps-Infrastruktur"],
                "priority": 6,
                "input_data": {},
            },
            {
                "title": "Dokumentation erstellen",
                "description": "Erstelle die vollständige Projektdokumentation",
                "assigned_role": "documentation",
                "depends_on": ["Qualitätssicherung", "Sicherheitsanalyse"],
                "priority": 3,
                "input_data": {},
            },
        ]

    async def execute(self, task: Task, context: str | None = None) -> Task:
        """Workflow-Planung als Task ausführen."""
        logger.info(f"  [OrchestratorAgent] Führe Planung aus: {task.title}")

        try:
            plan = await self.plan_workflow(
                Workflow(
                    workflow_id=task.workflow_id,
                    title=task.title,
                    description=task.description,
                )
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

            await self.report_status(
                task=task,
                state=TaskState.COMPLETED,
                summary=f"Workflow geplant mit {len(plan)} Tasks",
                artifacts=[{"type": "workflow_plan", "task_count": len(plan)}],
                next_steps=["Tasks an spezialisierte Agenten delegieren"],
            )

        except Exception as exc:
            task.state = TaskState.FAILED
            task.output_data = {"error": str(exc)}
            await self.report_status(
                task=task,
                state=TaskState.FAILED,
                summary="Fehler in der Workflow-Planung",
                error=str(exc),
            )
            logger.error(f"  [OrchestratorAgent] Fehler: {exc}")

        return task