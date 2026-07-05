"""Agent-Registry und alle spezialisierten Agenten."""

from __future__ import annotations

from typing import Any

from app.agents.base_agent import BaseAgent


class AgentRegistry:
    """Registry für alle verfügbaren Agenten – Singleton."""

    _agents: dict[str, BaseAgent] = {}
    _initialized = False

    @classmethod
    def initialize(cls) -> None:
        """Alle Agenten instanziieren und registrieren."""
        if cls._initialized:
            return

        from app.agents.requirements_agent import RequirementsAgent
        from app.agents.architect_agent import ArchitectAgent
        from app.agents.frontend_agent import FrontendAgent
        from app.agents.backend_agent import BackendAgent
        from app.agents.database_agent import DatabaseAgent
        from app.agents.devops_agent import DevOpsAgent
        from app.agents.qa_agent import QAAgent
        from app.agents.security_agent import SecurityAgent
        from app.agents.documentation_agent import DocumentationAgent
        from app.agents.github_agent import GitHubAgent
        from app.agents.orchestrator_agent import OrchestratorAgent

        instances: list[BaseAgent] = [
            RequirementsAgent(),
            ArchitectAgent(),
            FrontendAgent(),
            BackendAgent(),
            DatabaseAgent(),
            DevOpsAgent(),
            QAAgent(),
            SecurityAgent(),
            DocumentationAgent(),
            GitHubAgent(),
            OrchestratorAgent(),
        ]

        for agent in instances:
            cls._agents[agent.role.value] = agent

        cls._initialized = True

    @classmethod
    def get_agent(cls, role: str) -> BaseAgent | None:
        return cls._agents.get(role)

    @classmethod
    def list_agents(cls) -> list[dict[str, Any]]:
        return [
            {"role": a.role.value, "capabilities": a._capabilities}
            for a in cls._agents.values()
        ]

    @classmethod
    def get_orchestrator(cls):
        from app.agents.orchestrator_agent import OrchestratorAgent
        agent = cls._agents.get("orchestrator")
        if agent is None:
            agent = OrchestratorAgent()
            cls._agents["orchestrator"] = agent
        return agent


__all__ = [
    "AgentRegistry",
    "BaseAgent",
]