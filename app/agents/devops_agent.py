from __future__ import annotations
from loguru import logger
from app.agents.base_agent import BaseAgent
from app.models.enums import AgentRole, TaskState
from app.models.schemas import Task
from app.workspace import get_workspace
from app.workspace.writer import CODE_FILE_INSTRUCTIONS

class DevOpsAgent(BaseAgent):
    def __init__(self) -> None:
        super().__init__(role=AgentRole.DEVOPS)
        self._capabilities = ["CI/CD-Pipelines", "Docker", "Kubernetes", "Cloud-Infra (IaC)", "Monitoring"]
    @property
    def system_prompt(self) -> str:
        return (
            "Du bist der **DevOps Agent**. Liefere die Infrastruktur als echte Dateien: "
            "`Dockerfile`(s), `docker-compose.yml`, CI-Pipeline (z. B. `.github/workflows/ci.yml`), "
            "Env-Beispiele (`.env.example`) und ein Start-/Run-Skript – passend zu Backend/Frontend/DB. "
            "Achte darauf, dass das Projekt damit lokal startbar ist." + CODE_FILE_INSTRUCTIONS
        )
    async def execute(self, task: Task, context: str | None = None) -> Task:
        logger.info(f"[DevOpsAgent] {task.title}")
        try:
            await self.report_status(task, TaskState.IN_PROGRESS, "Starte DevOps")
            result = await self.think(task=task, context=context)
            files = get_workspace().extract_and_write(task.workflow_id, result)
            await self.share_with_team(task.workflow_id, f"## DevOps: {task.title}\n\n{result}", {"doc_type": "devops"})
            task.output_data = {"devops": result, "files": files}
            task.state = TaskState.COMPLETED
            await self.report_status(task, TaskState.COMPLETED, f"DevOps abgeschlossen ({len(files)} Dateien)",
                                     artifacts=[{"type": "code", "files": files}])
        except Exception as exc:
            task.state = TaskState.FAILED
            task.output_data = {"error": str(exc)}
            await self.report_status(task, TaskState.FAILED, "Fehler", error=str(exc))
        return task
