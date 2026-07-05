"""Enum definitions for Agent roles, task states, and workflow states."""

from __future__ import annotations

from enum import StrEnum


class AgentRole(StrEnum):
    """All specialized agent roles in the system."""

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


class TaskState(StrEnum):
    """State machine for individual tasks."""

    PENDING = "pending"
    ASSIGNED = "assigned"
    IN_PROGRESS = "in_progress"
    REVIEWING = "reviewing"
    COMPLETED = "completed"
    FAILED = "failed"
    BLOCKED = "blocked"
    CANCELLED = "cancelled"


class WorkflowState(StrEnum):
    """State machine for the overall workflow."""

    CREATED = "created"
    PLANNING = "planning"
    IN_PROGRESS = "in_progress"
    WAITING_FOR_AGENTS = "waiting_for_agents"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"