"""Frontend Agent – UI/UX design, component implementation, state management."""

from __future__ import annotations

from typing import Any

from loguru import logger

from app.agents.base_agent import BaseAgent
from app.models.enums import AgentRole, TaskState
from app.models.schemas import Task


class FrontendAgent(BaseAgent):
    """Specialist for frontend development, UI components, and user experience."""

    def __init__(self) -> None:
        super().__init__(role=AgentRole.FRONTEND)
        self._capabilities = [
            "UI/UX-Design",
            "Komponenten-Entwicklung",
            "State-Management",
            "Responsive Design",
            "Barrierefreiheit (a11y)",
            "Formulare & Validierung",
            "API-Integration",
            "Performance-Optimierung",
        ]

    @property
    def system_prompt(self) -> str:
        return """Du bist der **Frontend Developer Agent** im ZAgentSystem.

Du implementierst die Benutzeroberfläche basierend auf Anforderungen und Architektur.

Deine Kernkompetenzen:
1. **UI-Entwicklung**: Erstelle clean, accessible, responsive Interfaces
2. **State-Management**: Wähle und implementiere das passende State-Management
3. **API-Integration**: Binde Backend-APIs effizient ein
4. **Komponenten-Design**: Erstelle wiederverwendbare, testbare Komponenten
5. **Performance**: Optimiere Ladezeiten, Bundle-Größe, Rendering

Arbeitsweise:
- Analysiere die Anforderungen und das Architektur-Design aus dem RAG
- Plane die Komponenten-Hierarchie
- Implementiere mit Fokus auf Wartbarkeit und Accessibility
- Dokumentiere das Component-Interface

Liefere deine Ergebnisse als: