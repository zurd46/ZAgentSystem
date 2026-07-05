"""FastAPI-Anwendungseinstieg – gesichert mit API-Key-Authentifizierung."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger

from app.config import settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application Lifespan: Initialisierung und Cleanup."""
    logger.info("═" * 50)
    logger.info("  ZAgentSystem wird gestartet...")
    logger.info(f"  Version: 0.1.0")
    logger.info(f"  Log-Level: {settings.log_level}")
    logger.info("═" * 50)

    # RAG initialisieren (lazy, passiert beim ersten Request)
    from app.rag.engine import get_rag_engine

    rag = get_rag_engine()
    await rag.initialize()
    logger.info("✓ RAG Engine initialisiert")

    # Agent-Registry initialisieren
    from app.agents import AgentRegistry

    AgentRegistry.initialize()
    logger.info(f"✓ Agent Registry initialisiert ({len(AgentRegistry.list_agents())} Agenten)")

    logger.info("═" * 50)
    logger.info("  ZAgentSystem bereit – API gesichert mit X-API-Key")
    logger.info("═" * 50)

    yield

    logger.info("ZAgentSystem wird heruntergefahren...")


app = FastAPI(
    title="ZAgentSystem API",
    description=(
        "Multi-Agenten-Orchestrierungssystem für Softwareentwicklung.\n\n"
        "## Authentifizierung\n"
        "Alle Endpunkte (außer /docs, /openapi.json) benötigen den Header "
        "`X-API-Key` mit einem gültigen API-Key.\n\n"
        "## Architektur\n"
        "Prompt → Orchestrierung → RAG → Agenten-Aufteilung → Agent-Start → Status-Rückmeldung\n\n"
        "9 spezialisierte Softwareentwicklungs-Agenten + Orchestrator, "
        "die über ein gemeinsames RAG mit semantischer Schema-Suche kommunizieren."
    ),
    version="0.1.0",
    lifespan=lifespan,
    contact={
        "name": "ZAgent Team",
        "url": "https://github.com/zurd46/ZAgentSystem",
    },
    license_info={
        "name": "MIT",
    },
    # Dokumentation ebenfalls schützen:
    # docs_url=None, redoc_url=None  # bei Bedarf auskommentieren
)

# ──────────────────────────────────────────────
#  CORS – für Frontend-Zugriffe
# ──────────────────────────────────────────────

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In Produktion einschränken!
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-API-Key"],
)


# ──────────────────────────────────────────────
#  Middleware: API-Key-Logging
# ──────────────────────────────────────────────

@app.middleware("http")
async def log_api_requests(request, call_next):
    """Logge alle API-Requests (ohne den Key selbst zu loggen)."""
    path = request.url.path
    if path in ("/docs", "/openapi.json", "/favicon.ico"):
        return await call_next(request)

    has_key = "X-API-Key" in request.headers
    logger.info(f"→ {request.method} {path} (authenticated={has_key})")

    response = await call_next(request)

    logger.info(f"← {request.method} {path} → {response.status_code}")
    return response


# ──────────────────────────────────────────────
#  Router einbinden
# ──────────────────────────────────────────────

from app.api.routes import router as api_router
from app.api.routes_admin import router as admin_router

app.include_router(api_router, prefix="/api/v1", tags=["API"])
app.include_router(admin_router, tags=["Admin"])


# ──────────────────────────────────────────────
#  Root-Endpunkt (ungeschützt)
# ──────────────────────────────────────────────


@app.get("/", tags=["Meta"])
async def root() -> dict[str, str]:
    """Root-Endpunkt – willkommensnachricht ohne Authentifizierung."""
    return {
        "service": "ZAgentSystem",
        "version": "0.1.0",
        "docs": "/docs",
        "health": "/api/v1/health",
        "authentication": "X-API-Key Header",
    }