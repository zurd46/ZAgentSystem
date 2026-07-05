"""Enum-Definitionen für Agent-Rollen, Task-Zustände und Workflow-Zustände."""

from __future__ import annotations

from enum import StrEnum


class AgentRole(StrEnum):
    """Alle spezialisierten Agent-Rollen im System."""

    ORCHESTRATOR = "orchestrator"
    REQUIREMENTS = "requirements"
    ARCHITECT = "architect"
    FRONTEND = "frontend"
    BACKEND = "backend"
    DATABASE = "database"
    DEVOPS = "devops"
    QA = "qa"
    SECURITY = "security"
    DOCUMENTATION = "documentation"
    GITHUB = "github"


class TaskState(StrEnum):
    """Zustandsautomat für einzelne Tasks."""

    PENDING = "pending"
    ASSIGNED = "assigned"
    IN_PROGRESS = "in_progress"
    REVIEWING = "reviewing"
    COMPLETED = "completed"
    FAILED = "failed"
    BLOCKED = "blocked"
    CANCELLED = "cancelled"


class WorkflowState(StrEnum):
    """Zustandsautomat für den gesamten Workflow."""

    CREATED = "created"
    PLANNING = "planning"
    IN_PROGRESS = "in_progress"
    WAITING_FOR_AGENTS = "waiting_for_agents"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"