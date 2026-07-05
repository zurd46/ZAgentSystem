"""Zentraler API-Router mit allen geschützten Endpunkten."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from loguru import logger

from app.api.deps import verify_api_key
from app.models.enums import AgentRole
from app.models.schemas import (
    AgentExecuteRequest,
    AgentListResponse,
    HealthResponse,
    RAGQuery,
    RAGResult,
    Workflow,
    WorkflowRequest,
    WorkflowStatus,
)
from app.orchestration.orchestrator import get_orchestrator
from app.orchestration.workflow import WorkflowManager

router = APIRouter(dependencies=[Depends(verify_api_key)])


# ══════════════════════════════════════════════
#  Health / Meta
# ══════════════════════════════════════════════


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="System-Health-Check",
    description="Prüft, ob das System und alle Komponenten bereit sind.",
)
async def health_check() -> HealthResponse:
    """System-Gesundheitsprüfung inklusive aller Subsysteme."""
    from app.rag.engine import get_rag_engine

    rag = get_rag_engine()
    rag_ready = rag._initialized

    return HealthResponse(
        status="healthy" if rag_ready else "degraded",
        version="0.1.0",
        rag_initialized=rag_ready,
    )


# ══════════════════════════════════════════════
#  Workflow
# ══════════════════════════════════════════════


@router.post(
    "/workflows",
    response_model=Workflow,
    status_code=status.HTTP_201_CREATED,
    summary="Neuen Workflow starten",
    description=(
        "Startet einen vollständigen Softwareentwicklungs-Workflow. "
        "Der Orchestrator zerlegt das Projekt automatisch in Tasks, "
        "weist spezialisierte Agenten zu und führt alles aus."
    ),
)
async def create_workflow(request: WorkflowRequest) -> Workflow:
    """Einen neuen Workflow initialisieren und starten."""
    orchestrator = get_orchestrator()
    try:
        workflow = await orchestrator.start_workflow(request)
        logger.info(f"Workflow created: {workflow.workflow_id[:8]}...")
        return workflow
    except Exception as exc:
        logger.error(f"Failed to create workflow: {exc}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Workflow-Erstellung fehlgeschlagen: {exc}",
        )


@router.get(
    "/workflows/{workflow_id}",
    response_model=WorkflowStatus,
    summary="Workflow-Status abrufen",
    description="Liefert den detaillierten Status eines laufenden oder abgeschlossenen Workflows.",
)
async def get_workflow(workflow_id: str) -> WorkflowStatus:
    """Status eines Workflows abrufen (Tasks, Zustand, Fortschritt)."""
    manager = WorkflowManager()
    status_result = await manager.get_workflow_status(workflow_id)
    if status_result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Workflow {workflow_id} nicht gefunden.",
        )
    return status_result


@router.get(
    "/workflows",
    response_model=list[WorkflowStatus],
    summary="Alle Workflows auflisten",
    description="Listet alle Workflows mit ihrem aktuellen Status auf.",
)
async def list_workflows() -> list[WorkflowStatus]:
    """Alle vorhandenen Workflows auflisten."""
    manager = WorkflowManager()
    return await manager.list_workflows()


# ══════════════════════════════════════════════
#  Agents
# ══════════════════════════════════════════════


@router.get(
    "/agents",
    response_model=list[AgentListResponse],
    summary="Verfügbare Agenten auflisten",
    description="Zeigt alle spezialisierten Softwareentwicklungs-Agenten mit ihren Fähigkeiten.",
)
async def list_agents() -> list[AgentListResponse]:
    """Listet alle verfügbaren Agenten mit Rollen und Capabilities."""
    from app.agents import (
        ArchitectAgent,
        BackendAgent,
        DatabaseAgent,
        DevOpsAgent,
        DocumentationAgent,
        FrontendAgent,
        OrchestratorAgent,
        QAAgent,
        RequirementsAgent,
        SecurityAgent,
    )

    agent_instances = [
        RequirementsAgent(),
        ArchitectAgent(),
        FrontendAgent(),
        BackendAgent(),
        DatabaseAgent(),
        DevOpsAgent(),
        QAAgent(),
        SecurityAgent(),
        DocumentationAgent(),
        OrchestratorAgent(),
    ]

    return [
        AgentListResponse(role=a.role, capabilities=a._capabilities)
        for a in agent_instances
    ]


@router.post(
    "/agents/{role}/execute",
    summary="Agent direkt ausführen",
    description=(
        "Führt einen spezifischen Agenten direkt aus – ohne Workflow. "
        "Nützlich für Tests und Einzelaufgaben."
    ),
)
async def execute_agent_directly(
    role: AgentRole,
    request: AgentExecuteRequest,
) -> dict[str, Any]:
    """Einen einzelnen Agenten direkt mit einer Aufgabe betrauen."""
    from app.agents import (
        ArchitectAgent,
        BackendAgent,
        DatabaseAgent,
        DevOpsAgent,
        DocumentationAgent,
        FrontendAgent,
        OrchestratorAgent,
        QAAgent,
        RequirementsAgent,
        SecurityAgent,
    )

    agent_map = {
        AgentRole.REQUIREMENTS: RequirementsAgent(),
        AgentRole.ARCHITECT: ArchitectAgent(),
        AgentRole.FRONTEND: FrontendAgent(),
        AgentRole.BACKEND: BackendAgent(),
        AgentRole.DATABASE: DatabaseAgent(),
        AgentRole.DEVOPS: DevOpsAgent(),
        AgentRole.QA: QAAgent(),
        AgentRole.SECURITY: SecurityAgent(),
        AgentRole.DOCUMENTATION: DocumentationAgent(),
        AgentRole.ORCHESTRATOR: OrchestratorAgent(),
    }

    agent = agent_map.get(role)
    if agent is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Agent mit Rolle '{role.value}' nicht gefunden.",
        )

    from app.models.schemas import Task

    task = Task(
        workflow_id=request.workflow_id or f"direct_{role.value}",
        title=request.title,
        description=request.description,
        assigned_role=role,
        input_data=request.input_data or {},
    )

    try:
        # RAG initialisieren falls nötig
        from app.rag.engine import get_rag_engine
        rag = get_rag_engine()
        await rag.initialize()

        result = await agent.execute(task, context=request.context)
        return {
            "success": result.state.name == "COMPLETED",
            "task_id": result.task_id,
            "state": result.state.value,
            "output": result.output_data,
        }
    except Exception as exc:
        logger.error(f"Direct agent execution failed: {exc}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Agent-Ausführung fehlgeschlagen: {exc}",
        )


# ══════════════════════════════════════════════
#  RAG / Knowledge Base
# ══════════════════════════════════════════════


@router.post(
    "/rag/query",
    response_model=RAGResult,
    summary="Semantische RAG-Suche",
    description=(
        "Durchsucht die Wissensdatenbank mit semantischer Vektorsuche "
        "plus optionaler Metadaten-Filterung nach Agent-Rolle, Dokument-Typ etc."
    ),
)
async def query_rag(query: RAGQuery) -> RAGResult:
    """Semantische + Schema-gefilterte Suche in der Wissensdatenbank."""
    from app.rag.engine import get_rag_engine

    engine = get_rag_engine()
    try:
        return await engine.query(
            query=query.query,
            agent_role=query.agent_role,
            filter_criteria=query.filter_criteria or {},
            top_k=query.top_k or 5,
        )
    except Exception as exc:
        logger.error(f"RAG query failed: {exc}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"RAG-Suche fehlgeschlagen: {exc}",
        )


@router.post(
    "/rag/ingest",
    summary="Dokument in RAG aufnehmen",
    description=(
        "Nimmt ein Dokument in die Wissensdatenbank auf: "
        "Chunking, Embedding, Vektor-Speicherung mit Metadaten."
    ),
)
async def ingest_document(
    content: str,
    metadata: dict[str, Any] | None = None,
    document_id: str | None = None,
) -> dict[str, Any]:
    """Dokument in den Vektor-Store aufnehmen."""
    if not content or len(content.strip()) < 10:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Der Inhalt muss mindestens 10 Zeichen lang sein.",
        )

    from app.rag.engine import get_rag_engine

    engine = get_rag_engine()
    try:
        chunk_ids = await engine.ingest_document(
            content=content,
            metadata=metadata or {},
            document_id=document_id,
        )
        return {
            "status": "success",
            "chunk_ids": chunk_ids,
            "count": len(chunk_ids),
            "message": f"Dokument mit {len(chunk_ids)} Chunks aufgenommen.",
        }
    except Exception as exc:
        logger.error(f"Ingestion failed: {exc}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"RAG-Ingestion fehlgeschlagen: {exc}",
        )


@router.delete(
    "/rag/documents/{document_id}",
    summary="Dokument aus RAG löschen",
    description="Entfernt ein Dokument und alle zugehörigen Chunks aus dem Vektor-Store.",
)
async def delete_document(document_id: str) -> dict[str, str]:
    """Dokument aus der Wissensdatenbank entfernen."""
    from app.rag.engine import get_rag_engine

    engine = get_rag_engine()
    try:
        await engine.delete_document(document_id)
        return {
            "status": "success",
            "message": f"Dokument {document_id} gelöscht.",
        }
    except Exception as exc:
        logger.error(f"Document deletion failed: {exc}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Löschen fehlgeschlagen: {exc}",
        )


# ══════════════════════════════════════════════
#  Kommunikation / Bus
# ══════════════════════════════════════════════


@router.get(
    "/communication/history",
    summary="Nachrichtenverlauf abrufen",
    description="Ruft den Kommunikationsverlauf zwischen Agenten ab – optional gefiltert.",
)
async def get_communication_history(
    workflow_id: str | None = None,
    role: AgentRole | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    """Nachrichtenverlauf des Communication Bus abrufen."""
    from app.communication.bus import get_communication_bus

    bus = get_communication_bus()
    messages = bus.get_history(
        workflow_id=workflow_id,
        role=role,
        limit=min(limit, 500),
    )
    return [m.model_dump() for m in messages]