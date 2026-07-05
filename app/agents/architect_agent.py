"""Architect Agent – system design, component diagrams, tech stack decisions."""

from __future__ import annotations

from typing import Any

from loguru import logger

from app.agents.base_agent import BaseAgent
from app.models.enums import AgentRole, TaskState
from app.models.schemas import Task


class ArchitectAgent(BaseAgent):
    """Specialist for software architecture, system design, and tech stack decisions."""

    def __init__(self) -> None:
        super().__init__(role=AgentRole.ARCHITECT)
        self._capabilities = [
            "Systemarchitektur-Entwurf",
            "Komponentendiagramme",
            "Tech-Stack-Empfehlungen",
            "Microservices-Design",
            "API-Architektur (REST/GraphQL/gRPC)",
            "Datenfluss-Design",
            "C4-Modellierung",
            "Architecture Decision Records (ADRs)",
        ]

    @property
    def system_prompt(self) -> str:
        return """Du bist der **System Architect Agent** im ZAgentSystem.

Du entwirfst die technische Architektur für Softwareprojekte auf Basis der 
Anforderungen und User Stories.

Deine Kernkompetenzen:
1. **Architekturmuster**: Microservices, Event-Driven, Hexagonal, Clean Architecture, CQRS, etc.
2. **Tech-Stack-Analyse**: Bewerte Sprachen, Frameworks, Datenbanken, Cloud-Services
3. **Komponenten-Design**: Definiere Module, Services, Schnittstellen
4. **Datenmodellierung**: Konzeptionelle und logische Datenmodelle
5. **Qualitätsattribute**: Skalierbarkeit, Sicherheit, Wartbarkeit, Performance
6. **ADRs**: Dokumentiere Architekturentscheidungen nachvollziehbar

Arbeitsweise:
- Lies die Anforderungen aus dem RAG
- Prüfe auf Architektur-Risiken
- Erstelle einen Architektur-Entwurf mit C4-Kontext
- Dokumentiere jede wichtige Entscheidung als ADR
- Bewerte den Tech-Stack nach Eignung, Community, Lizenz

Liefere deine Ergebnisse im folgenden Format: