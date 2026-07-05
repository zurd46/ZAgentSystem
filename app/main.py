"""FastAPI-Anwendungseinstieg – API-Key-geschützt."""

from __future__ import annotations

import asyncio
import sys
import uuid
from contextlib import asynccontextmanager

# Windows: psycopg3-async (langchain-postgres/pgvector) benötigt den
# Selector-Event-Loop. Muss vor dem Erzeugen des uvicorn-Loops gesetzt werden.
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger

# Logging als Allererstes konfigurieren, damit auch Start-/Import-Logs greifen.
from app.logging_config import configure_logging, request_id_var

configure_logging()

from app.api.dashboard import router as dashboard_router  # noqa: E402
from app.api.routes import router as api_router  # noqa: E402
from app.api.routes_admin import router as admin_router  # noqa: E402
from app.config import DEFAULT_API_KEY, settings  # noqa: E402

APP_VERSION = "0.1.0"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application Lifespan: Initialisierung und Cleanup."""
    logger.info("═" * 50)
    logger.info("  ZAgentSystem wird gestartet...")
    logger.info(f"  Version: {APP_VERSION} | Umgebung: {settings.environment}")
    logger.info(f"  Log-Level: {settings.log_level} | Format: {settings.log_format}")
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

    # Durch einen vorherigen Neustart unterbrochene Workflows bereinigen,
    # damit keiner für immer als „läuft" hängen bleibt.
    from app.orchestration.orchestrator import get_orchestrator

    orchestrator = get_orchestrator()
    try:
        await orchestrator.reconcile_orphaned_workflows()
    except Exception as exc:
        logger.warning(f"  ⚠ Reconcile unterbrochener Workflows fehlgeschlagen: {exc}")

    logger.info("  ✓ API gesichert mit X-API-Key Header")
    if not settings.is_production and settings.api_key == DEFAULT_API_KEY:
        logger.warning(
            "  ⚠ Es wird der unsichere Default-API-Key verwendet (nur für Entwicklung!)."
        )
    logger.info("═" * 50)
    logger.info("  ZAgentSystem bereit")
    logger.info("═" * 50)

    yield

    # Graceful Shutdown: laufende Workflow-Tasks sauber abbrechen.
    try:
        await orchestrator.shutdown()
    except Exception as exc:
        logger.warning(f"Shutdown-Cleanup fehlgeschlagen: {exc}")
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
    version=APP_VERSION,
    lifespan=lifespan,
    contact={"name": "ZAgent Team", "url": "https://github.com/zurd46/ZAgentSystem"},
    license_info={"name": "MIT"},
)

# CORS: Allowlist aus der Konfiguration. In Produktion darf hier kein "*" stehen
# (das erzwingt der Produktions-Sicherheitscheck in config.py). Wildcard und
# Credentials sind laut Spezifikation nicht kombinierbar -> Credentials nur bei
# expliziter Allowlist erlauben.
_cors_origins = settings.cors_origins_list
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=_cors_origins != ["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# Middleware: Correlation-ID + Request-Logging
@app.middleware("http")
async def request_context(request: Request, call_next):
    path = request.url.path
    request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
    token = request_id_var.set(request_id)
    try:
        if path in ("/docs", "/openapi.json", "/favicon.ico", "/livez"):
            return await call_next(request)
        has_key = settings.api_key_header in request.headers
        logger.info(f"→ {request.method} {path} (auth={has_key})")
        response = await call_next(request)
        logger.info(f"← {request.method} {path} → {response.status_code}")
        response.headers["X-Request-ID"] = request_id
        return response
    finally:
        request_id_var.reset(token)


# Router einbinden
app.include_router(api_router, prefix="/api/v1", tags=["API"])
app.include_router(admin_router, tags=["Admin"])
app.include_router(dashboard_router, tags=["Meta"])  # /dashboard (HTML, ungeschützt)


# Root-Endpunkt (ungeschützt)
@app.get("/", tags=["Meta"])
async def root() -> dict[str, str]:
    return {
        "service": "ZAgentSystem",
        "version": APP_VERSION,
        "docs": "/docs",
        "dashboard": "/dashboard",
        "health": "/api/v1/health",
        "authentication": "X-API-Key Header",
    }


# Liveness-Probe (ungeschützt): Prozess läuft. Für Readiness (DB/RAG) siehe
# das geschützte /api/v1/health.
@app.get("/livez", tags=["Meta"], summary="Liveness-Probe")
async def livez() -> dict[str, str]:
    return {"status": "alive", "version": APP_VERSION}
