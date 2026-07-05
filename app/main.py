"""FastAPI-Anwendungseinstieg – API-Key-geschützt."""

from __future__ import annotations

import asyncio
import sys
from contextlib import asynccontextmanager

# Windows: psycopg3-async (langchain-postgres/pgvector) benötigt den
# Selector-Event-Loop. Muss vor dem Erzeugen des uvicorn-Loops gesetzt werden.
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger

from app.api.dashboard import router as dashboard_router
from app.api.routes import router as api_router
from app.api.routes_admin import router as admin_router
from app.config import settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application Lifespan: Initialisierung und Cleanup."""
    logger.info("═" * 50)
    logger.info("  ZAgentSystem wird gestartet...")
    logger.info("  Version: 0.1.0")
    logger.info(f"  Log-Level: {settings.log_level}")
    logger.info("═" * 50)

    # RAG initialisieren (best-effort: Server startet auch ohne erreichbare DB
    # im degraded-Modus; RAG-Init wird beim ersten Zugriff erneut versucht).
    from app.rag.engine import get_rag_engine
    rag = get_rag_engine()
    try:
        await rag.initialize()
        logger.info("  ✓ RAG Engine initialisiert")
    except Exception as exc:
        logger.warning(f"  ⚠ RAG Engine nicht initialisiert – Start im degraded-Modus: {exc}")

    # Agent-Registry initialisieren
    from app.agents import AgentRegistry
    AgentRegistry.initialize()
    logger.info(f"  ✓ Agent Registry ({len(AgentRegistry.list_agents())} Agenten)")

    # Unterbrochene Workflows (durch vorherigen Neustart eingefroren) bereinigen.
    try:
        from app.orchestration.workflow import get_workflow_manager
        await get_workflow_manager().recover_interrupted()
    except Exception as exc:
        logger.warning(f"  ⚠ Recovery unterbrochener Workflows fehlgeschlagen: {exc}")

    logger.info("  ✓ API gesichert mit X-API-Key Header")
    logger.info("═" * 50)
    logger.info("  ZAgentSystem bereit")
    logger.info("═" * 50)

    yield

    logger.info("ZAgentSystem heruntergefahren.")


app = FastAPI(
    title="ZAgentSystem API",
    description=(
        "Multi-Agenten-Orchestrierungssystem für Softwareentwicklung.\n\n"
        "## Authentifizierung\n"
        "Alle Endpunkte benötigen den Header `X-API-Key` mit einem gültigen API-Key.\n\n"
        "## Architektur\n"
        "Prompt → Orchestrierung → RAG → Agenten-Aufteilung → Agent-Start → Status\n\n"
        "9 spezialisierte Softwareentwicklungs-Agenten + Orchestrator."
    ),
    version="0.1.0",
    lifespan=lifespan,
    contact={"name": "ZAgent Team", "url": "https://github.com/zurd46/ZAgentSystem"},
    license_info={"name": "MIT"},
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Middleware: Request-Logging
@app.middleware("http")
async def log_requests(request, call_next):
    path = request.url.path
    if path in ("/docs", "/openapi.json", "/favicon.ico"):
        return await call_next(request)
    has_key = "X-API-Key" in request.headers
    logger.info(f"→ {request.method} {path} (auth={has_key})")
    response = await call_next(request)
    logger.info(f"← {request.method} {path} → {response.status_code}")
    return response


# Router einbinden
app.include_router(api_router, prefix="/api/v1", tags=["API"])
app.include_router(admin_router, tags=["Admin"])
app.include_router(dashboard_router, tags=["Meta"])  # /dashboard (HTML, ungeschützt)


# Root-Endpunkt (ungeschützt)
@app.get("/", tags=["Meta"])
async def root() -> dict[str, str]:
    return {
        "service": "ZAgentSystem",
        "version": "0.1.0",
        "docs": "/docs",
        "dashboard": "/dashboard",
        "health": "/api/v1/health",
        "authentication": "X-API-Key Header",
    }