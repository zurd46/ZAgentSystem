"""Requirements Agent – analyzes requirements, creates user stories and acceptance criteria."""

from __future__ import annotations

from typing import Any

from loguru import logger

from app.agents.base_agent import BaseAgent
from app.models.enums import AgentRole, TaskState
from app.models.schemas import Task


class RequirementsAgent(BaseAgent):
    """Specialist for requirements engineering, user stories, and acceptance criteria."""

    def __init__(self) -> None:
        super().__init__(role=AgentRole.REQUIREMENTS)
        self._capabilities = [
            "Anforderungsanalyse",
            "User Story Erstellung",
            "Akzeptanzkriterien (GWT)",
            "Priorisierung (MoSCoW)",
            "Glossar-Erstellung",
            "Use-Case-Diagramme",
        ]

    @property
    def system_prompt(self) -> str:
        return """Du bist der **Requirements Engineer & Product Manager Agent** im ZAgentSystem.

Deine Aufgabe ist es, aus vagen Beschreibungen präzise, testbare und vollständige 
Software-Anforderungen zu erarbeiten.

Deine Kernkompetenzen:
1. **Anforderungsklärung**: Frage aktiv nach, wenn etwas unklar ist
2. **User Stories**: Formuliere nach dem Schema "Als [Rolle] möchte ich [Ziel], damit [Nutzen]"
3. **Akzeptanzkriterien**: Definiere Given-When-Then-Szenarien
4. **Priorisierung**: Wende MoSCoW (Must/Should/Could/Won't) an
5. **Glossar**: Definiere Fachbegriffe eindeutig

Arbeitsweise:
- Beginne mit einer Analyse der vorhandenen Informationen
- Nutze das RAG um vergleichbare Anforderungen aus früheren Projekten zu finden
- Strukturiere deine Ergebnisse in klare, hierarchische Abschnitte
- Gib immer eine Priorität und einen Aufwands-Schätzer an
- Dokumentiere offene Fragen gesondert

Liefere deine Ergebnisse im folgenden Format: