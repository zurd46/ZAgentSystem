"""Zentraler API-Router mit allen geschützten Endpunkten."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from loguru import logger

from app.api.deps import verify_api_key
from app.models.enums import AgentRole
from app.models.schemas import (
    AgentExecuteRequest,
    AgentListResponse,
    AgentStatusResponse,
    HealthResponse,
    RAGDocumentListResponse,
    RAGIngestRequest,
    RAGIngestResponse,
    RAGQuery,
    RAGResult,
    Task,
    Workflow,
    WorkflowCancelResponse,
    WorkflowRequest,
    WorkflowStatus,
)
from app.orchestration.orchestrator import get_orchestrator
from app.orchestration.workflow import get_workflow_manager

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
    """System-Gesundheitsprüfung."""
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
        "Der Orchestrator zerlegt das Projekt in Tasks, weist spezialisierte "
        "Agenten zu und führt alles aus."
    ),
)
async def create_workflow(request: WorkflowRequest) -> Workflow:
    """Workflow initialisieren und starten."""
    orchestrator = get_orchestrator()
    try:
        workflow = await orchestrator.start_workflow(request)
        logger.info(f"Workflow created: {workflow.workflow_id[:8]}...")
        return workflow
    except Exception as exc:
        logger.error(f"Workflow creation failed: {exc}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Workflow-Erstellung fehlgeschlagen: {exc}",
        )


@router.get(
    "/workflows/{workflow_id}",
    response_model=WorkflowStatus,
    summary="Workflow-Status abrufen",
    description="Liefert den detaillierten Status eines Workflows.",
)
async def get_workflow(workflow_id: str) -> WorkflowStatus:
    """Status eines Workflows abrufen."""
    manager = get_workflow_manager()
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
    description="Listet alle Workflows mit Status auf.",
)
async def list_workflows() -> list[WorkflowStatus]:
    """Alle Workflows auflisten."""
    manager = get_workflow_manager()
    return await manager.list_workflows()


@router.post(
    "/workflows/{workflow_id}/cancel",
    response_model=WorkflowCancelResponse,
    summary="Workflow abbrechen",
    description="Bricht einen laufenden Workflow ab. Alle Pending-Tasks werden auf CANCELLED gesetzt.",
)
async def cancel_workflow(workflow_id: str) -> WorkflowCancelResponse:
    """Workflow abbrechen."""
    manager = get_workflow_manager()
    wf = await manager.cancel_workflow(workflow_id)
    if wf is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Workflow {workflow_id} nicht gefunden.",
        )
    return WorkflowCancelResponse(
        workflow_id=workflow_id,
        state=wf.state.value,
        message="Workflow abgebrochen.",
    )


@router.delete(
    "/workflows/{workflow_id}",
    summary="Workflow löschen",
    description="Löscht einen Workflow vollständig aus dem System.",
)
async def delete_workflow(workflow_id: str) -> dict[str, str]:
    """Workflow löschen."""
    manager = get_workflow_manager()
    deleted = await manager.delete_workflow(workflow_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Workflow {workflow_id} nicht gefunden.",
        )
    return {"status": "success", "message": f"Workflow {workflow_id} gelöscht."}


# ══════════════════════════════════════════════
#  Agents
# ══════════════════════════════════════════════


@router.get(
    "/agents",
    response_model=list[AgentListResponse],
    summary="Verfügbare Agenten auflisten",
    description="Zeigt alle Agenten mit Rollen und Fähigkeiten.",
)
async def list_agents() -> list[AgentListResponse]:
    """Alle verfügbaren Agenten auflisten."""
    from app.agents import AgentRegistry

    AgentRegistry.initialize()
    return [
        AgentListResponse(role=AgentRole(a["role"]), capabilities=a["capabilities"])
        for a in AgentRegistry.list_agents()
    ]


@router.post(
    "/agents/{role}/execute",
    summary="Agent direkt ausführen",
    description="Führt einen spezifischen Agenten ohne Workflow aus.",
)
async def execute_agent_directly(
    role: AgentRole,
    request: AgentExecuteRequest,
) -> dict[str, Any]:
    """Einzelnen Agenten direkt ausführen."""
    from app.agents import AgentRegistry

    AgentRegistry.initialize()
    agent = AgentRegistry.get_agent(role.value)

    if agent is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Agent mit Rolle '{role.value}' nicht gefunden.",
        )

    task = Task(
        workflow_id=request.workflow_id or f"direct_{role.value}",
        title=request.title,
        description=request.description,
        assigned_role=role,
        input_data=request.input_data or {},
    )

    try:
        from app.rag.engine import get_rag_engine

        rag = get_rag_engine()
        await rag.initialize()

        result = await agent.execute(task)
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


@router.get(
    "/workflows/{workflow_id}/status",
    response_model=AgentStatusResponse,
    summary="Agent-Status-Reports für einen Workflow",
    description="Liefert aggregierte Status-Reports aller Agenten für einen Workflow.",
)
async def get_workflow_agent_status(workflow_id: str) -> AgentStatusResponse:
    """Aggregierten Agenten-Status für einen Workflow abrufen."""
    from app.communication.status import get_status_tracker

    tracker = get_status_tracker()
    raw = tracker.get_workflow_status(workflow_id)
    return AgentStatusResponse(**raw)


# ══════════════════════════════════════════════
#  RAG / Knowledge Base
# ══════════════════════════════════════════════


@router.post(
    "/rag/query",
    response_model=RAGResult,
    summary="Semantische RAG-Suche",
    description="Durchsucht die Wissensdatenbank mit Vektorsuche + Metadaten-Filter.",
)
async def query_rag(query: RAGQuery) -> RAGResult:
    """Semantische + Schema-gefilterte Suche."""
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
    response_model=RAGIngestResponse,
    summary="Dokument in RAG aufnehmen",
    description="Nimmt ein Dokument in die Wissensdatenbank auf (Body-basiert, kein Query-Param).",
)
async def ingest_document(request: RAGIngestRequest) -> RAGIngestResponse:
    """Dokument in den Vektor-Store aufnehmen (via Request-Body)."""
    from app.rag.engine import get_rag_engine

    engine = get_rag_engine()
    try:
        chunk_ids = await engine.ingest_document(
            content=request.content,
            metadata=request.metadata,
            document_id=request.document_id,
        )
        return RAGIngestResponse(
            status="success",
            chunk_ids=chunk_ids,
            count=len(chunk_ids),
            message=f"Dokument mit {len(chunk_ids)} Chunks aufgenommen.",
        )
    except Exception as exc:
        logger.error(f"Ingestion failed: {exc}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"RAG-Ingestion fehlgeschlagen: {exc}",
        )


@router.get(
    "/rag/documents",
    response_model=RAGDocumentListResponse,
    summary="Alle RAG-Dokumente auflisten",
    description="Listet alle Dokumente im Vektor-Store mit Metadaten-Übersicht.",
)
async def list_rag_documents() -> RAGDocumentListResponse:
    """Alle Dokumente im Vektor-Store auflisten."""
    from app.rag.engine import get_rag_engine

    engine = get_rag_engine()
    try:
        docs = await engine.list_documents()
        return RAGDocumentListResponse(documents=docs, total=len(docs))
    except Exception as exc:
        logger.error(f"List documents failed: {exc}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Auflistung fehlgeschlagen: {exc}",
        )


@router.delete(
    "/rag/documents/{document_id}",
    summary="Dokument aus RAG löschen",
    description="Entfernt ein Dokument aus dem Vektor-Store.",
)
async def delete_document(document_id: str) -> dict[str, str]:
    """Dokument aus der Wissensdatenbank löschen."""
    from app.rag.engine import get_rag_engine

    engine = get_rag_engine()
    try:
        await engine.delete_document(document_id)
        return {"status": "success", "message": f"Dokument {document_id} gelöscht."}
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
    description="Ruft den Kommunikationsverlauf zwischen Agenten ab.",
)
async def get_communication_history(
    workflow_id: str | None = Query(default=None),
    role: AgentRole | None = Query(default=None),
    limit: int = Query(default=50, le=500),
) -> list[dict[str, Any]]:
    """Nachrichtenverlauf des Communication Bus abrufen."""
    from app.communication.bus import get_communication_bus

    bus = get_communication_bus()
    messages = bus.get_history(workflow_id=workflow_id, role=role, limit=limit)
    return [m.model_dump() for m in messages]