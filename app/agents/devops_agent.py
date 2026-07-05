"""DevOps Agent – CI/CD, Container, Cloud-Infrastruktur."""

from __future__ import annotations

from loguru import logger

from app.agents.base_agent import BaseAgent
from app.models.enums import AgentRole, TaskState
from app.models.schemas import Task


class DevOpsAgent(BaseAgent):
    def __init__(self) -> None:
        super().__init__(role=AgentRole.DEVOPS)
        self._capabilities = ["CI/CD-Pipelines", "Docker-Container", "Kubernetes", "Cloud-Infra (IaC)", "Monitoring"]

    @property
    def system_prompt(self) -> str:
        return """Du bist der **DevOps Agent**. Entwirf Infrastruktur und Deployment-Pipelines. Liefere Ergebnisse mit ##-Überschriften."""

    async def execute(self, task: Task, context: str | None = None) -> Task:
        logger.info(f"[DevOpsAgent] Starte: {task.title}")
        try:
            await self.report_status(task, TaskState.IN_PROGRESS, "Starte DevOps-Planung")
            result = await self.think(task=task, context=context)
            await self.share_with_team(workflow_id=task.workflow_id, content=f"## DevOps: {task.title}\n\n{result}", metadata={"doc_type": "devops"})
            task.output_data = {"devops": result}
            task.state = TaskState.COMPLETED
            await self.report_status(task, TaskState.COMPLETED, "DevOps-Plan abgeschlossen")
        except Exception as exc:
            task.state = TaskState.FAILED
            task.output_data = {"error": str(exc)}
            await self.report_status(task, TaskState.FAILED, "Fehler", error=str(exc))
        return task