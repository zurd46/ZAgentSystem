"""Zentraler API-Router mit allen geschützten Endpunkten."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from loguru import logger

from app.api.deps import verify_api_key
from app.api.rate_limit import rate_limiter
from app.models.enums import AgentRole
from app.models.schemas import (
    AgentExecuteRequest,
    AgentListResponse,
    HealthResponse,
    RAGQuery,
    RAGResult,
    Task,
    Workflow,
    WorkflowRequest,
    WorkflowStatus,
)
from app.orchestration.orchestrator import get_orchestrator
from app.orchestration.workflow import get_workflow_manager

router = APIRouter(dependencies=[Depends(rate_limiter), Depends(verify_api_key)])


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
    """System-Readiness-Prüfung (RAG + Datenbank).

    Für reine Liveness (Prozess läuft) siehe den ungeschützten ``GET /livez``.
    """
    import asyncio

    from app.rag.engine import get_rag_engine

    rag = get_rag_engine()
    rag_ready = rag._initialized

    # DB-Ping im Threadpool – die Session-Schicht arbeitet synchron/blockierend,
    # so blockiert der Health-Check nicht den Event-Loop.
    db_ok = await asyncio.to_thread(_db_ping)

    return HealthResponse(
        status="healthy" if (rag_ready and db_ok) else "degraded",
        version="0.1.0",
        rag_initialized=rag_ready,
        database_connected=db_ok,
        checks={"rag": rag_ready, "database": db_ok},
    )


def _db_ping() -> bool:
    """Synchroner DB-Erreichbarkeitstest (in Threadpool aufrufen)."""
    from sqlalchemy import text

    from app.db.connection import db_manager

    try:
        with db_manager.session_factory() as session:
            session.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


@router.get(
    "/usage",
    summary="LLM-Verbrauch & Kosten",
    description=(
        "Aggregierter Token-Verbrauch und geschätzte Kosten (USD) – gesamt, pro "
        "Modell und pro Agenten-Rolle. Basis für Kostenkontrolle und Budgets."
    ),
)
async def get_usage() -> dict[str, Any]:
    """Aktuellen LLM-Verbrauch (Tokens/Kosten) abrufen."""
    from app.observability.usage import get_usage_tracker

    return get_usage_tracker().snapshot()


# ══════════════════════════════════════════════
#  Workflow
# ══════════════════════════════════════════════


@router.post(
    "/workflows",
    response_model=Workflow,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Neuen Workflow starten (asynchron)",
    description=(
        "Nimmt einen Softwareentwicklungs-Workflow an und startet ihn im "
        "Hintergrund. Kehrt **sofort** mit Status `planning` zurück; der "
        "Fortschritt wird über `GET /workflows/{id}` abgefragt. Der Orchestrator "
        "zerlegt das Projekt in Tasks, weist Agenten zu und führt sie level-weise aus."
    ),
)
async def create_workflow(request: WorkflowRequest) -> Workflow:
    """Workflow annehmen und im Hintergrund starten."""
    orchestrator = get_orchestrator()
    try:
        workflow = await orchestrator.start_workflow(request)
        logger.info(f"Workflow angenommen: {workflow.workflow_id[:8]}... (läuft im Hintergrund)")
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
    "/workflows/stop-all",
    summary="Alle laufenden Workflows sofort abbrechen (Not-Stop)",
    description="Bricht ALLE laufenden Workflows ab (unterbricht auch die LM-Studio-Generierung).",
)
async def stop_all_workflows() -> dict[str, Any]:
    """Not-Stop: alle laufenden Workflows abbrechen."""
    cancelled = await get_orchestrator().cancel_all()
    return {"status": "stopped", "cancelled": cancelled}


@router.post(
    "/workflows/{workflow_id}/cancel",
    summary="Workflow abbrechen (Stop)",
    description="Bricht einen laufenden Workflow sofort ab (unterbricht den LM-Studio-Request).",
)
async def cancel_workflow(workflow_id: str) -> dict[str, Any]:
    """Einen laufenden Workflow sofort stoppen."""
    ok = await get_orchestrator().cancel_workflow(workflow_id)
    if not ok:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Workflow {workflow_id} nicht gefunden.",
        )
    return {"status": "cancelled", "workflow_id": workflow_id}


# ══════════════════════════════════════════════
#  Generierter Code (Projekt-Dateien)
# ══════════════════════════════════════════════


@router.get(
    "/workflows/{workflow_id}/files",
    summary="Erzeugte Projekt-Dateien auflisten",
    description="Listet alle vom Agentensystem erzeugten Dateien eines Workflows.",
)
async def list_generated_files(workflow_id: str) -> dict[str, Any]:
    """Alle erzeugten Dateien eines Workflows (Pfad + Größe)."""
    from app.workspace import get_workspace

    files = get_workspace().list_files(workflow_id)
    return {"workflow_id": workflow_id, "count": len(files), "files": files}


@router.get(
    "/workflows/{workflow_id}/files/{file_path:path}",
    summary="Inhalt einer erzeugten Datei",
    description="Liefert den Inhalt einer erzeugten Projekt-Datei als Text.",
)
async def get_generated_file(workflow_id: str, file_path: str) -> dict[str, Any]:
    """Inhalt einer einzelnen erzeugten Datei."""
    from app.workspace import get_workspace

    content = get_workspace().read_file(workflow_id, file_path)
    if content is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Datei '{file_path}' nicht gefunden.",
        )
    return {"workflow_id": workflow_id, "path": file_path, "content": content}


@router.get(
    "/workflows/{workflow_id}/download",
    summary="Erzeugtes Projekt als ZIP herunterladen",
    description="Packt alle erzeugten Dateien des Workflows als ZIP (komplette Ordnerstruktur).",
)
async def download_generated_project(workflow_id: str):
    """Das komplette erzeugte Projekt als ZIP-Download."""
    import io
    import zipfile

    from fastapi.responses import StreamingResponse

    from app.workspace import get_workspace

    ws = get_workspace()
    root = ws.workflow_dir(workflow_id)
    files = ws.list_files(workflow_id)
    if not files:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Keine erzeugten Dateien für diesen Workflow.",
        )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in files:
            zf.write(root / f["path"], arcname=f["path"])
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="project_{workflow_id[:8]}.zip"'},
    )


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

        result = await agent.run(task)  # run() = mit Retry + Lernen aus Fehlern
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
    summary="Dokument in RAG aufnehmen",
    description="Nimmt ein Dokument in die Wissensdatenbank auf.",
)
async def ingest_document(
    content: str = Query(..., min_length=10, description="Dokumenten-Inhalt"),
    metadata_json: str | None = Query(default=None, description="Metadaten als JSON-String"),
    document_id: str | None = Query(default=None, description="Optionale Dokumenten-ID"),
) -> dict[str, Any]:
    """Dokument in den Vektor-Store aufnehmen."""
    import json

    metadata = {}
    if metadata_json:
        try:
            metadata = json.loads(metadata_json)
        except json.JSONDecodeError:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="metadata_json muss gültiges JSON sein.",
            )

    from app.rag.engine import get_rag_engine

    engine = get_rag_engine()
    try:
        chunk_ids = await engine.ingest_document(
            content=content, metadata=metadata, document_id=document_id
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
#  Lessons / Lernen aus Fehlern
# ══════════════════════════════════════════════


@router.get(
    "/lessons",
    summary="Gelernte Lektionen abrufen",
    description=(
        "Listet die aus Fehlern (und Erfolgen) gelernten Lektionen aus der "
        "semantischen DB. Optional nach Rolle und Outcome (failure/success) gefiltert."
    ),
)
async def list_lessons(
    role: AgentRole | None = Query(default=None, description="Nach Agenten-Rolle filtern"),
    outcome: str | None = Query(default=None, description="'failure' oder 'success'"),
    query: str = Query(default="Fehler Lektion Aufgabe Ergebnis Vorgehen", min_length=3),
    limit: int = Query(default=50, ge=1, le=50),
) -> dict[str, Any]:
    """Gelernte Lektionen einsehen (Lern-Dashboard)."""
    from app.rag.engine import get_rag_engine

    engine = get_rag_engine()
    try:
        lessons = await engine.list_lessons(
            agent_role=role, outcome=outcome, query=query, top_k=limit
        )
        return {"count": len(lessons), "lessons": lessons}
    except Exception as exc:
        logger.error(f"Lessons-Abruf fehlgeschlagen: {exc}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Lessons konnten nicht geladen werden: {exc}",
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
    messages = await bus.get_history_async(workflow_id=workflow_id, role=role, limit=limit)
    return [m.model_dump() for m in messages]