"""Pydantic models for all data flowing through the system."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from .enums import AgentRole, TaskState, WorkflowState


# ──────────────────────────────────────────────
#  Agent Communication
# ──────────────────────────────────────────────


class AgentMessage(BaseModel):
    """A message sent between agents via the communication bus."""

    message_id: str = Field(default_factory=lambda: f"msg_{datetime.utcnow().timestamp()}")
    sender_role: AgentRole
    recipient_role: AgentRole | None = None  # None = broadcast
    workflow_id: str
    task_id: str | None = None
    content: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    message_type: str = "general"  # general, status, request, response, review


class AgentStatus(BaseModel):
    """Status report sent by an agent after executing a task."""

    agent_role: AgentRole
    workflow_id: str
    task_id: str
    state: TaskState
    summary: str
    details: str | None = None
    artifacts: list[dict[str, Any]] = Field(default_factory=list)
    duration_seconds: float | None = None
    error: str | None = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    next_steps: list[str] = Field(default_factory=list)
    dependencies_satisfied: bool = True
    needs_review: bool = False


# ──────────────────────────────────────────────
#  Tasks & Workflows
# ──────────────────────────────────────────────


class Task(BaseModel):
    """A single unit of work assigned to an agent."""

    task_id: str = Field(default_factory=lambda: f"task_{datetime.utcnow().timestamp()}")
    workflow_id: str
    title: str
    description: str
    assigned_role: AgentRole | None = None
    state: TaskState = TaskState.PENDING
    depends_on: list[str] = Field(default_factory=list)
    input_data: dict[str, Any] = Field(default_factory=dict)
    output_data: dict[str, Any] = Field(default_factory=dict)
    priority: int = 0
    created_at: datetime = Field(default_factory=datetime.utcnow)
    started_at: datetime | None = None
    completed_at: datetime | None = None


class TaskResult(BaseModel):
    """Result returned after a task execution."""

    task_id: str
    workflow_id: str
    success: bool
    summary: str
    output: dict[str, Any] = Field(default_factory=dict)
    artifacts: list[dict[str, Any]] = Field(default_factory=list)
    error: str | None = None
    duration_seconds: float | None = None


class Workflow(BaseModel):
    """Top-level workflow representing a software development project."""

    workflow_id: str = Field(default_factory=lambda: f"wf_{datetime.utcnow().timestamp()}")
    title: str
    description: str
    state: WorkflowState = WorkflowState.CREATED
    tasks: list[Task] = Field(default_factory=list)
    current_task_index: int = 0
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    completed_at: datetime | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class WorkflowRequest(BaseModel):
    """Request to start a new workflow."""

    title: str
    description: str
    context: str = ""
    requirements: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class WorkflowStatus(BaseModel):
    """Full status of a workflow for API responses."""

    workflow_id: str
    title: str
    state: WorkflowState
    tasks: list[Task]
    current_task: Task | None = None
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None = None


# ──────────────────────────────────────────────
#  RAG Models
# ──────────────────────────────────────────────


class DocumentChunk(BaseModel):
    """A chunked document stored in the vector store."""

    chunk_id: str
    document_id: str
    content: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    embedding: list[float] | None = None
    chunk_index: int = 0


class RAGQuery(BaseModel):
    """A query to the RAG system."""

    query: str
    agent_role: AgentRole | None = None
    filter_criteria: dict[str, Any] = Field(default_factory=dict)
    top_k: int = 5
    min_score: float = 0.7


class RAGResult(BaseModel):
    """Result from a RAG query."""

    query: str
    chunks: list[DocumentChunk]
    total_found: int
    execution_time_ms: float