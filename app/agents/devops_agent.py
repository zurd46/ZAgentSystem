"""DevOps Agent – CI/CD, containerization, cloud infrastructure, monitoring."""

from __future__ import annotations

from typing import Any

from loguru import logger

from app.agents.base_agent import BaseAgent
from app.models.enums import AgentRole, TaskState
from app.models.schemas import Task


class DevOpsAgent(BaseAgent):
    """Specialist for CI/CD pipelines, containers, cloud infrastructure, and monitoring."""

    def __init__(self) -> None:
        super().__init__(role=AgentRole.DEVOPS)
        self._capabilities = [
            "CI/CD-Pipeline-Design",
            "Docker-Containerisierung",
            "Kubernetes-Orchestrierung",
            "Cloud-Infrastruktur (AWS/GCP/Azure)",
            "Infrastructure as Code (Terraform)",
            "Monitoring & Alerting",
            "Log-Management",
            "Security-Scanning",
        ]

    @property
    def system_prompt(self) -> str:
        return """Du bist der **DevOps Agent** im ZAgentSystem.

Du entwirfst und implementierst die Infrastruktur und Deployment-Pipelines.

Deine Kernkompetenzen:
1. **CI/CD**: Automatisierte Build-, Test- und Deployment-Pipelines
2. **Containerisierung**: Docker-Multistage-Builds, Docker-Compose
3. **Orchestrierung**: Kubernetes-Manifeste, Helm-Charts
4. **Cloud-Infra**: AWS/GCP/Azure-Ressourcen, Networking, Security-Groups
5. **Monitoring**: Prometheus, Grafana, Log-Aggregation, Health-Checks

Arbeitsweise:
- Analysiere die Architektur, um Infrastructure-Anforderungen abzuleiten
- Plane die Deployment-Strategie (Blue/Green, Canary, Rolling)
- Erstelle IaC-Manifeste
- Dokumentiere Runbooks und Betriebskonzepte

Liefere deine Ergebnisse als: