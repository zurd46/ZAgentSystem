"""Pydantic-Modelle für API-Anfragen, API-Antworten und interne Datenstrukturen."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from .enums import AgentRole, TaskState, WorkflowState


# ══════════════════════════════════════════════
#  API Request-Modelle
# ══════════════════════════════════════════════


class WorkflowRequest(BaseModel):
    """Anfrage zum Starten eines neuen Softwareentwicklungs-Workflows."""

    title: str = Field(..., min_length=3, max_length=200, description="Projekt-Titel")
    description: str = Field(
        ..., min_length=10, max_length=5000, description="Detaillierte Projektbeschreibung"
    )
    context: str = Field(
        default="",
        max_length=10000,
        description="Zusätzlicher Kontext (Teamgröße, Tech-Stack, Randbedingungen)",
    )
    requirements: list[str] = Field(
        default_factory=list, description="Liste spezifischer Anforderungen"
    )
    metadata: dict[str, Any] = Field(default_factory=dict, description="Beliebige Metadaten")


class AgentExecuteRequest(BaseModel):
    """Anfrage zur direkten Ausführung eines einzelnen Agenten."""

    title: str = Field(..., min_length=3, max_length=200)
    description: str = Field(..., min_length=10, max_length=5000)
    workflow_id: str | None = Field(default=None)
    context: str | None = Field(default=None)
    input_data: dict[str, Any] = Field(default_factory=dict)


class RAGQuery(BaseModel):
    """Anfrage an das RAG-System für semantische Suche."""

    query: str = Field(..., min_length=3, max_length=2000, description="Suchtext")
    agent_role: AgentRole | None = Field(
        default=None, description="Optional: auf Agenten-Rolle filtern"
    )
    filter_criteria: dict[str, Any] = Field(
        default_factory=dict, description="Weitere Metadaten-Filter"
    )
    top_k: int = Field(default=5, ge=1, le=50, description="Anzahl Ergebnisse")
    min_score: float = Field(default=0.0, ge=0.0, le=1.0, description="Minimale Relevanz (0.0 = kein Filter)")


class RAGIngestRequest(BaseModel):
    """Anfrage zur Aufnahme eines Dokuments in das RAG-System (Body-basiert)."""

    content: str = Field(..., min_length=10, description="Dokumenten-Inhalt")
    metadata: dict[str, Any] = Field(default_factory=dict, description="Metadaten für alle Chunks")
    document_id: str | None = Field(default=None, description="Optionale Dokumenten-ID")


# ══════════════════════════════════════════════
#  API Response-Modelle
# ══════════════════════════════════════════════


class HealthResponse(BaseModel):
    """Antwort des Health-Endpunkts."""

    status: str = Field(..., description="'healthy', 'degraded' oder 'unhealthy'")
    version: str = Field(..., description="Systemversion")
    rag_initialized: bool = Field(..., description="Ist das RAG-System bereit?")
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class AgentListResponse(BaseModel):
    """Ein einzelner Agent in der Agentenliste."""

    role: AgentRole = Field(..., description="Rolle des Agenten")
    capabilities: list[str] = Field(..., description="Fähigkeiten dieses Agenten")


class RAGResult(BaseModel):
    """Ergebnis einer RAG-Suche."""

    query: str
    chunks: list[dict[str, Any]] = Field(
        ..., description="Gefundene Chunks mit Metadaten und Scores"
    )
    total_found: int
    execution_time_ms: float


class RAGIngestResponse(BaseModel):
    """Antwort nach RAG-Ingestion."""

    status: str
    chunk_ids: list[str]
    count: int
    message: str


class RAGDocumentListResponse(BaseModel):
    """Antwort: Liste der Dokumente im Vektor-Store."""

    documents: list[dict[str, Any]]
    total: int


class WorkflowCancelResponse(BaseModel):
    """Antwort nach Workflow-Abbruch."""

    workflow_id: str
    state: str
    message: str


class AgentStatusResponse(BaseModel):
    """Aggregierter Status-Report aller Agenten für einen Workflow."""

    workflow_id: str
    total_reports: int
    agent_states: dict[str, str]
    completed: list[str]
    failed: list[str]
    active: list[str]
    latest_reports: list[dict[str, Any]]


# ══════════════════════════════════════════════
#  Interne Modelle
# ══════════════════════════════════════════════


class AgentMessage(BaseModel):
    """Nachricht zwischen Agenten via Communication Bus."""

    message_id: str = Field(
        default_factory=lambda: f"msg_{datetime.utcnow().timestamp()}"
    )
    sender_role: AgentRole
    recipient_role: AgentRole | None = None
    workflow_id: str
    task_id: str | None = None
    content: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    message_type: str = "general"


class AgentStatus(BaseModel):
    """Statusbericht eines Agenten nach Aufgabenausführung."""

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


class Task(BaseModel):
    """Eine einzelne Arbeitseinheit, die einem Agenten zugewiesen wird."""

    task_id: str = Field(
        default_factory=lambda: f"task_{datetime.utcnow().timestamp()}"
    )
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
    """Ergebnis einer Aufgabenausführung."""

    task_id: str
    workflow_id: str
    success: bool
    summary: str
    output: dict[str, Any] = Field(default_factory=dict)
    artifacts: list[dict[str, Any]] = Field(default_factory=list)
    error: str | None = None
    duration_seconds: float | None = None


class Workflow(BaseModel):
    """Ein Softwareentwicklungs-Workflow mit allen Tasks."""

    workflow_id: str = Field(
        default_factory=lambda: f"wf_{datetime.utcnow().timestamp()}"
    )
    title: str
    description: str
    state: WorkflowState = WorkflowState.CREATED
    tasks: list[Task] = Field(default_factory=list)
    current_task_index: int = 0
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    completed_at: datetime | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class WorkflowStatus(BaseModel):
    """Vollständiger Status-Report für einen Workflow (API-Antwort)."""

    workflow_id: str
    title: str
    state: WorkflowState
    tasks: list[Task]
    current_task: Task | None = None
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None = None


class DocumentChunk(BaseModel):
    """Ein gechunkter Textabschnitt mit Embedding und Metadaten."""

    chunk_id: str
    document_id: str
    content: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    embedding: list[float] | None = None
    chunk_index: int = 0