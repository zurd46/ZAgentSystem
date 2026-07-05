# ZAgentSystem

**Intelligent Agent Orchestration System for Software Development**

ZAgentSystem ist ein multi-agentisches Orchestrierungs-Framework, das spezialisierte
KI-Agenten für die gesamte Softwareentwicklung koordiniert. Die Agenten kommunizieren
über einen Message-Bus und teilen Wissen über ein gemeinsames RAG (Retrieval-Augmented
Generation) mit semantischer, schema-gefilterter Suche.

Technisch basiert das System auf **FastAPI** (API-Layer), **LangChain** (LLM- und
Embedding-Anbindung), **PostgreSQL + pgvector** (Vektor-Store) und einer eigenen
Orchestrierungs-Engine (topologische Sortierung + parallele Ausführungs-Level).

## Architektur

```
Prompt (WorkflowRequest)
      │
      ▼
  Orchestrator ──► OrchestratorAgent erstellt Task-Plan (per LLM, mit Fallback-Plan)
      │
      ▼
  Planner (Kahn) ──► topologische Sortierung in parallele Level
      │
      ▼
  Level-weise Ausführung der Fachagenten (asyncio.gather, mit Timeout)
      │            │
      │            ├─ retrieve_context()  ← RAG (pgvector)
      │            ├─ think()             ← LLM (Provider-Factory)
      │            └─ share_with_team()   → RAG (Cross-Agent-Wissen)
      ▼
  Status via Communication-Bus + StatusTracker ──► WorkflowStatus (API)
```

### Agenten-Rollen

| Rolle           | Aufgabe                                             |
|-----------------|-----------------------------------------------------|
| `orchestrator`  | Workflow-Planung, Delegation, Abhängigkeiten        |
| `requirements`  | Anforderungsanalyse, User Stories, Akzeptanzkriterien |
| `architect`     | Systemarchitektur (C4), Tech-Stack, ADRs            |
| `frontend`      | UI/UX, Komponenten, State-Management                |
| `backend`       | APIs, Business-Logik, Service-Layer                 |
| `database`      | Schema-Design, Index-Strategien, Migrationen        |
| `devops`        | CI/CD, Container, IaC, Monitoring                   |
| `qa`            | Teststrategie, Reviews, Testabdeckung               |
| `security`      | Threat Modeling (STRIDE), OWASP, Security-Review    |
| `documentation` | Technische Doku, API-Docs, ADRs, READMEs            |

## LLM-Provider

Alle unterstützten Provider sprechen die OpenAI-kompatible Chat-Completions-API und
werden über `LLM_PROVIDER` ausgewählt:

`openai` · `openrouter` · `together` · `lmstudio` (lokal) · `ollama` (lokal)

Generische Overrides (`LLM_MODEL`, `LLM_BASE_URL`, `LLM_API_KEY`) haben Vorrang vor den
Provider-Defaults. Embeddings können über `EMBEDDING_PROVIDER` separat gewählt werden
(OpenRouter bietet keinen Embeddings-Endpunkt).

> Hinweis: Bei lokalen Embedding-Modellen muss `VECTOR_DIMENSION` zur Modell-Dimension
> passen (z. B. `nomic-embed-text` = 768).

## Quickstart

### Mit Docker Compose (empfohlen)

```bash
cp .env.example .env          # Keys / Provider eintragen
docker compose up --build
```

Startet PostgreSQL (mit pgvector) und die API auf http://localhost:8000.

### Lokal

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e .                                    # oder: pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```

Voraussetzung lokal: erreichbare PostgreSQL-Instanz mit `pgvector` (siehe `DATABASE_URL`).

## API

Interaktive Dokumentation: http://localhost:8000/docs

**Authentifizierung:** Alle Endpunkte unter `/api/v1` und `/admin` erfordern den Header
`X-API-Key` (Wert aus `API_KEY`, Default `zk-dev-key-12345`).

| Methode & Pfad                        | Beschreibung                          |
|---------------------------------------|---------------------------------------|
| `GET  /`                              | Service-Info (ungeschützt)            |
| `GET  /api/v1/health`                 | Health-Check (RAG-Status)             |
| `POST /api/v1/workflows`              | Neuen Workflow starten                |
| `GET  /api/v1/workflows`              | Alle Workflows auflisten              |
| `GET  /api/v1/workflows/{id}`         | Workflow-Status abrufen               |
| `GET  /api/v1/agents`                 | Verfügbare Agenten auflisten          |
| `POST /api/v1/agents/{role}/execute`  | Einzelnen Agenten direkt ausführen    |
| `POST /api/v1/rag/query`              | Semantische RAG-Suche                 |
| `POST /api/v1/rag/ingest`             | Dokument in RAG aufnehmen             |
| `DELETE /api/v1/rag/documents/{id}`   | Dokument aus RAG löschen              |
| `GET  /api/v1/communication/history`  | Nachrichtenverlauf des Bus            |
| `POST /admin/reset`                   | System zurücksetzen                   |
| `GET  /admin/config`                  | Konfiguration (Secrets maskiert)      |

### Beispiel

```bash
curl -X POST http://localhost:8000/api/v1/workflows \
  -H "X-API-Key: zk-dev-key-12345" \
  -H "Content-Type: application/json" \
  -d '{"title": "Todo-App", "description": "Eine einfache Todo-App mit REST-API und Web-UI."}'
```

## Projektstruktur

```
app/
├── main.py             FastAPI-App, Lifespan, Middleware, Router-Einbindung
├── config.py           Zentrale Konfiguration (pydantic-settings)
├── agents/             BaseAgent + 10 spezialisierte Agenten + AgentRegistry
├── api/                Router (routes, routes_admin) + Auth-Dependencies
├── communication/      Message-Bus + StatusTracker
├── db/                 PGVector-Store + DB-Manager
├── llm/                Provider-Factory (Chat- & Embedding-Modelle)
├── models/             Pydantic-Schemas + Enums
├── orchestration/      WorkflowOrchestrator, Planner, WorkflowManager
└── rag/                RAG-Engine, Retriever, EmbeddingManager
```

## Entwicklung

```bash
pip install -e ".[dev]"
ruff check app
mypy app
pytest
```

## Lizenz

MIT
