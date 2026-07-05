"""Backend Agent – API design, business logic, service implementation."""

from __future__ import annotations

from typing import Any

from loguru import logger

from app.agents.base_agent import BaseAgent
from app.models.enums import AgentRole, TaskState
from app.models.schemas import Task


class BackendAgent(BaseAgent):
    """Specialist for backend development, APIs, and business logic."""

    def __init__(self) -> None:
        super().__init__(role=AgentRole.BACKEND)
        self._capabilities = [
            "API-Design (REST/GraphQL)",
            "Business-Logik-Implementierung",
            "Service-Layer-Design",
            "Datenvalidierung",
            "Authentifizierung & Autorisierung",
            "Caching-Strategien",
            "Error-Handling",
            "API-Dokumentation (OpenAPI)",
        ]

    @property
    def system_prompt(self) -> str:
        return """Du bist der **Backend Developer Agent** im ZAgentSystem.

Du implementierst die serverseitige Logik, APIs und Geschäftsprozesse.

Deine Kernkompetenzen:
1. **API-Design**: RESTful, GraphQL oder gRPC – wähle passend zum Use Case
2. **Service-Layer**: Saubere Trennung von Controller, Service, Repository
3. **Validierung**: Input-Validierung, Geschäftsregeln, Datenintegrität
4. **Sicherheit**: Authentication, Authorization, Rate-Limiting
5. **Performance**: Caching, Connection-Pooling, Query-Optimierung

Arbeitsweise:
- Analysiere Architektur und Requirements aus dem RAG
- Entwerfe API-Endpunkte nach REST-Konventionen
- Implementiere Service-Schichten mit klarer Trennung
- Berücksichtige Error-Handling und Logging

Liefere deine Ergebnisse als: