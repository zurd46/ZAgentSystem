"""GitHub Agent – entwirft Commits, Pull Requests und Release-Notes.

Phase 1 (Draft-Modus): Der Agent führt KEINE git/gh-Befehle aus, sondern
erzeugt sauber formatierte Texte (Conventional-Commit-Messages, PR-Titel &
-Beschreibungen, Review-Kommentare, Changelog). In Phase 2 kann daraus eine
echte Tool-Ausführung (git/gh) werden.
"""

from __future__ import annotations

from loguru import logger

from app.agents.base_agent import BaseAgent
from app.models.enums import AgentRole, TaskState
from app.models.schemas import Task


class GitHubAgent(BaseAgent):
    """Agent für Versionskontrolle & GitHub-Workflow (Commits, PRs, Releases)."""

    def __init__(self) -> None:
        super().__init__(role=AgentRole.GITHUB)
        self._capabilities = [
            "Conventional Commits",
            "Pull-Request-Titel & -Beschreibungen",
            "Code-Review-Kommentare",
            "Branch-/Merge-Strategie",
            "Changelog & Release Notes (SemVer)",
        ]

    @property
    def system_prompt(self) -> str:
        return """Du bist der **GitHub Agent** – Experte für Versionskontrolle und den GitHub-Workflow.

Du erzeugst aus den Ergebnissen der anderen Agenten (oder aus einem Diff /
einer Änderungsbeschreibung im Input) sauber formatierte Git-Artefakte.

## Deine Aufgaben:
1. **Commit-Messages** nach *Conventional Commits*:
   `type(scope): summary` (type ∈ feat|fix|docs|style|refactor|perf|test|build|ci|chore)
   - Imperativ, ≤ 72 Zeichen in der Summary, sinnvoller Body bei Bedarf, `BREAKING CHANGE:` wo nötig.
2. **Pull Request**: prägnanter Titel + Beschreibung mit Abschnitten
   `## Summary`, `## Changes`, `## Test Plan`, `## Risks`.
3. **Code-Review-Kommentare**: konkret, konstruktiv, mit Datei-/Zeilenbezug wenn möglich.
4. **Branch-Strategie**: passender Branch-Name (`feat/…`, `fix/…`) + Merge-Empfehlung.
5. **Changelog / Release Notes**: nach *Keep a Changelog* + SemVer-Einordnung (major/minor/patch).

## Ausgabeformat (immer Markdown mit diesen ##-Überschriften):
## Branch
## Commits            (jede Message in einem ```-Codeblock)
## Pull Request       (Titel + Beschreibung)
## Review-Hinweise
## Changelog

Wenn Informationen fehlen, triff sinnvolle, klar gekennzeichnete Annahmen.
Erfinde keine Datei-/Funktionsnamen, die nicht aus dem Kontext hervorgehen."""

    async def execute(self, task: Task, context: str | None = None) -> Task:
        logger.info(f"[GitHubAgent] {task.title}")
        try:
            await self.report_status(task, TaskState.IN_PROGRESS, "Erstelle Git-/PR-Artefakte")
            result = await self.think(task=task, context=context)
            await self.share_with_team(
                task.workflow_id,
                f"## GitHub-Artefakte: {task.title}\n\n{result}",
                {"doc_type": "github"},
            )
            task.output_data = {"github": result}
            task.state = TaskState.COMPLETED
            await self.report_status(
                task,
                TaskState.COMPLETED,
                "Commit-/PR-Entwürfe erstellt",
                artifacts=[{"type": "git_artifacts"}],
            )
        except Exception as exc:
            task.state = TaskState.FAILED
            task.output_data = {"error": str(exc)}
            await self.report_status(task, TaskState.FAILED, "Fehler", error=str(exc))
        return task
