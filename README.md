# ZAgentSystem

**Multi-Agenten-Orchestrierung für die Softwareentwicklung**

ZAgentSystem koordiniert spezialisierte KI-Agenten über den gesamten
Softwareentwicklungs-Zyklus. Die Agenten kommunizieren über einen Message-Bus,
teilen Wissen über ein gemeinsames RAG (PostgreSQL + pgvector) und lernen über
Läufe hinweg aus Fehlern und Erfolgen (Self-Healing mit Lessons-Learned).

Technischer Stack: **FastAPI** (API), **LangChain** (LLM-/Embedding-Anbindung),
**PostgreSQL + pgvector** (Vektor-Store), eigene **Orchestrierungs-Engine**
(topologische Sortierung + parallele Ausführungs-Level).

> **Phasen-Hinweis:** Aktuell (Phase 1) arbeiten die Agenten **beratend** – sie
> erzeugen Analysen, Entwürfe, Code-Vorschläge und Commit-/PR-Texte als
> strukturierten Text. Sie schreiben (noch) keine Dateien und führen kein
> `git`/`gh` aus. **Phase 2** (geplant) ergänzt echte Tool-Ausführung
> (Code ins Repo schreiben, Commits/PRs, Tests laufen lassen).

---

## Inhalt

- [Features](#features)
- [Architektur](#architektur)
- [Agenten](#agenten)
- [Voraussetzungen](#voraussetzungen)
- [Installation](#installation)
  - [Variante A: Docker Compose](#variante-a-docker-compose-komplett)
  - [Variante B: Lokal (venv)](#variante-b-lokal-venv)
- [Konfiguration (.env)](#konfiguration-env)
  - [LLM-Provider](#llm-provider)
  - [Per-Agent-Modelle](#per-agent-modelle)
  - [LM Studio einrichten](#lm-studio-einrichten)
  - [Modell-Empfehlung nach GPU-VRAM](#modell-empfehlung-nach-gpu-vram)
  - [Embeddings & VECTOR_DIMENSION](#embeddings--vector_dimension)
  - [Vollständige Variablen-Referenz](#vollständige-variablen-referenz)
- [Datenbank (pgvector)](#datenbank-pgvector)
- [Starten & Verifizieren](#starten--verifizieren)
- [API-Referenz](#api-referenz)
- [Tests](#tests)
- [Projektstruktur](#projektstruktur)
- [Troubleshooting](#troubleshooting)
- [Roadmap](#roadmap)
- [Lizenz](#lizenz)

---

## Features

- **11 spezialisierte Agenten** inkl. GitHub-Agent (Commits/PRs/Changelog)
- **Multi-Provider-LLM** – OpenAI-kompatibel: `openai`, `openrouter`, `together`,
  `lmstudio` (lokal), `ollama` (lokal)
- **Modell pro Agent** – Provider, Modell, Temperatur und Token-Limit je Rolle frei wählbar
- **RAG-Wissensaustausch** – Agenten teilen Ergebnisse semantisch über pgvector
- **Self-Healing** – automatischer Retry mit aus Fehlern gelernten Lektionen; Lessons-Dashboard
- **Parallele Orchestrierung** – topologische Sortierung (Kahn) + level-weise `asyncio`-Ausführung
- **Gesicherte API** – `X-API-Key`-Header auf allen `/api/v1`- und `/admin`-Endpunkten

---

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
  Level-weise Ausführung der Fachagenten (asyncio.gather, mit Timeout + Retry)
      │            │
      │            ├─ retrieve_context()  ← RAG (pgvector)
      │            ├─ recall_lessons()    ← frühere Fehler/Erfolge (pgvector)
      │            ├─ think()             ← LLM (Provider-Factory, Modell je Rolle)
      │            └─ share_with_team()   → RAG (Cross-Agent-Wissen)
      ▼
  Status via Communication-Bus + StatusTracker ──► WorkflowStatus (API)
```

---

## Agenten

| Rolle           | Aufgabe                                                   |
|-----------------|----------------------------------------------------------|
| `orchestrator`  | Workflow-Planung, Delegation, Abhängigkeiten             |
| `requirements`  | Anforderungsanalyse, User Stories, Akzeptanzkriterien    |
| `architect`     | Systemarchitektur, Tech-Stack, ADRs                      |
| `frontend`      | UI/UX, Komponenten, State-Management                     |
| `backend`       | APIs, Business-Logik, Service-Layer                      |
| `database`      | Schema-Design, Index-Strategien, Migrationen             |
| `devops`        | CI/CD, Container, IaC, Monitoring                        |
| `qa`            | Teststrategie, Reviews, Testabdeckung                    |
| `security`      | Threat Modeling (STRIDE), OWASP, Security-Review         |
| `documentation` | Technische Doku, API-Docs, ADRs, READMEs                 |
| `github`        | Conventional Commits, PR-Titel/-Beschreibung, Changelog  |

---

## Voraussetzungen

| Komponente | Version / Hinweis |
|------------|-------------------|
| **Python** | ≥ 3.11 |
| **PostgreSQL + pgvector** | via Docker (`pgvector/pgvector:pg16`) oder eigene Instanz |
| **Docker Desktop** | für Variante A und die einfachste DB-Bereitstellung |
| **LLM-Zugang** | Cloud-Key (OpenRouter/OpenAI/Together) **oder** lokal (LM Studio / Ollama) |
| **Git** | zum Klonen |

---

## Installation

```bash
git clone https://github.com/zurd46/ZAgentSystem.git
cd ZAgentSystem
cp .env.example .env          # anschließend .env anpassen (siehe Konfiguration)
```

### Variante A: Docker Compose (komplett)

Startet PostgreSQL (mit pgvector) **und** die API in einem Rutsch.

```bash
docker compose up --build
```

- API: http://localhost:8000  ·  Swagger-UI: http://localhost:8000/docs
- PostgreSQL: `localhost:5432` (DB `zagentsystem`, User/Passwort `zagent`)

> **Lokale LLMs aus dem Container erreichen:** Läuft LM Studio/Ollama auf dem
> Host, muss der Container `host.docker.internal` statt `localhost` verwenden.
> In der `.env` dann z. B. `LMSTUDIO_BASE_URL=http://host.docker.internal:1234/v1`.

Nur die Datenbank starten (wenn die API lokal laufen soll):

```bash
docker compose up -d postgres
```

### Variante B: Lokal (venv)

**Windows (PowerShell):**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt          # oder: pip install -e ".[dev]"
```

**Linux/macOS:**

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt          # oder: pip install -e ".[dev]"
```

Datenbank bereitstellen (empfohlen via Docker):

```bash
docker compose up -d postgres
```

API starten:

```bash
uvicorn app.main:app --reload
```

> Der Server startet auch **ohne** erreichbare DB im „degraded"-Modus; die
> RAG-Initialisierung wird beim ersten Zugriff erneut versucht.

---

## Konfiguration (.env)

Alle Einstellungen werden aus `.env` bzw. Umgebungsvariablen geladen
(`app/config.py`). Kopiere `.env.example` nach `.env` und passe die Werte an.

### LLM-Provider

Alle Provider sprechen die **OpenAI-kompatible** Chat-API; die Auswahl erfolgt über
`LLM_PROVIDER`:

| Provider     | `LLM_PROVIDER` | Basis-URL (Default)              | Key nötig |
|--------------|----------------|----------------------------------|-----------|
| OpenAI       | `openai`       | (OpenAI-Standard)                | ja        |
| OpenRouter   | `openrouter`   | `https://openrouter.ai/api/v1`   | ja        |
| Together AI  | `together`     | `https://api.together.xyz/v1`    | ja        |
| LM Studio    | `lmstudio`     | `http://localhost:1234/v1`       | Token*    |
| Ollama       | `ollama`       | `http://localhost:11434/v1`      | nein      |

\* Neuere LM-Studio-Versionen verlangen einen echten API-Token (siehe unten).

Generische Overrides `LLM_MODEL` / `LLM_BASE_URL` / `LLM_API_KEY` haben Vorrang –
gelten aber **nur für den aktiven Chat-Provider**, nicht für den Embedding-Provider.

### Per-Agent-Modelle

Über `AGENT_OVERRIDES` (JSON) kann jeder Rolle ein eigenes Modell/Provider/
Temperatur/Token-Limit zugewiesen werden. Fehlende Felder fallen auf die globalen
Defaults zurück.

```dotenv
AGENT_OVERRIDES={"architect":{"provider":"openrouter","model":"anthropic/claude-3.5-sonnet"},"backend":{"provider":"ollama","model":"qwen2.5-coder","temperature":0.1},"requirements":{"model":"qwen2.5-7b-instruct","temperature":0.4}}
```

Unterstützte Rollen: `orchestrator`, `requirements`, `architect`, `frontend`,
`backend`, `database`, `devops`, `qa`, `security`, `documentation`, `github`.

### LM Studio einrichten

1. **Server starten:** LM Studio → Tab *Developer/Server* → *Start Server* (Port 1234).
2. **API-Token erzeugen:** *Developer → API-Token*. Der Platzhalter `lm-studio`
   wird von neueren Versionen als „Malformed API token" (**HTTP 401**) abgelehnt.
   Den echten Token in `LMSTUDIO_API_KEY` eintragen.
3. **JIT-Loading aktivieren**, damit der Server Modelle nach dem `model`-Namen lädt.
4. **Modelle laden** (Chat + Embedding). Die Namen in `AGENT_OVERRIDES` /
   `LMSTUDIO_MODEL` müssen **exakt** der „API model name"-Kennung in LM Studio
   entsprechen.

```dotenv
LLM_PROVIDER=lmstudio
LMSTUDIO_BASE_URL=http://localhost:1234/v1
LMSTUDIO_API_KEY=<echter-token-aus-lm-studio>
LMSTUDIO_MODEL=qwen2.5-coder-32b-instruct
LMSTUDIO_EMBEDDING_MODEL=text-embedding-nomic-embed-text-v1.5
EMBEDDING_PROVIDER=lmstudio
```

### Modell-Empfehlung nach GPU-VRAM

Da Tasks pro Level **parallel** laufen, verhindert eine kleine, gleichzeitig
geladene Modell-Auswahl das langsame Nachladen (Swap-Thrashing). Beispiel für
eine **32-GB-GPU** (Zwei-Modell-Strategie, beide + Embedding passen gemeinsam in
den VRAM):

```dotenv
LLM_PROVIDER=lmstudio
LMSTUDIO_MODEL=qwen2.5-coder-32b-instruct
AGENT_OVERRIDES={"orchestrator":{"model":"qwen2.5-coder-32b-instruct","temperature":0.2},"requirements":{"model":"qwen2.5-7b-instruct","temperature":0.4},"architect":{"model":"qwen2.5-coder-32b-instruct","temperature":0.3},"frontend":{"model":"qwen2.5-coder-32b-instruct","temperature":0.3},"backend":{"model":"qwen2.5-coder-32b-instruct","temperature":0.1},"database":{"model":"qwen2.5-coder-32b-instruct","temperature":0.1},"devops":{"model":"qwen2.5-coder-32b-instruct","temperature":0.2},"qa":{"model":"qwen2.5-coder-32b-instruct","temperature":0.2},"security":{"model":"qwen2.5-coder-32b-instruct","temperature":0.2},"documentation":{"model":"qwen2.5-7b-instruct","temperature":0.3},"github":{"model":"qwen2.5-coder-32b-instruct","temperature":0.2}}
```

| VRAM   | Empfehlung |
|--------|------------|
| ~8 GB  | ein 7B-Coder (`qwen2.5-coder-7b-instruct`) für alle Rollen |
| ~16 GB | `qwen2.5-coder-14b-instruct` für alle Rollen |
| ~32 GB | `qwen2.5-coder-32b-instruct` (Code/Reasoning) + `qwen2.5-7b-instruct` (Text) |
| ≥48 GB | zusätzlich ein Reasoning-Modell für `architect`/`security` möglich |

Einfachste Variante: `AGENT_OVERRIDES={}` setzen – dann nutzen alle Agenten
`LMSTUDIO_MODEL` (ein geladenes Modell, maximaler Kontext-Puffer).

### Embeddings & VECTOR_DIMENSION

- Embeddings werden über `EMBEDDING_PROVIDER` gewählt (Default = `LLM_PROVIDER`).
- **OpenRouter hat keinen Embeddings-Endpunkt** – dort automatischer Fallback auf
  OpenAI. Für rein lokalen Betrieb `EMBEDDING_PROVIDER=lmstudio` (oder `ollama`).
- **`VECTOR_DIMENSION` muss zur Modell-Dimension passen** (z. B.
  `nomic-embed-text` = **768**, OpenAI `text-embedding-3-*` = **1536**). Änderst du
  das Embedding-Modell, muss die Dimension zur pgvector-Spalte passen – sonst eine
  frische DB verwenden.

### Vollständige Variablen-Referenz

| Variable | Default | Beschreibung |
|----------|---------|--------------|
| `API_KEY` | `zk-dev-key-12345` | API-Key für alle geschützten Endpunkte |
| `API_KEY_HEADER` | `X-API-Key` | Header-Name für den API-Key |
| `LLM_PROVIDER` | `openai` | Aktiver Chat-Provider |
| `LLM_MODEL` / `LLM_BASE_URL` / `LLM_API_KEY` | – | Generische Overrides (nur aktiver Provider) |
| `OPENAI_API_KEY` / `OPENAI_MODEL` | – / `gpt-4-turbo` | OpenAI Chat |
| `OPENAI_EMBEDDING_MODEL` | `text-embedding-3-small` | OpenAI Embeddings |
| `OPENROUTER_API_KEY` / `OPENROUTER_MODEL` | – / `openai/gpt-4o-mini` | OpenRouter |
| `TOGETHER_API_KEY` / `TOGETHER_MODEL` | – / `meta-llama/Llama-3.3-70B-Instruct-Turbo` | Together AI |
| `TOGETHER_EMBEDDING_MODEL` | `togethercomputer/m2-bert-80M-8k-retrieval` | Together Embeddings |
| `LMSTUDIO_BASE_URL` | `http://localhost:1234/v1` | LM-Studio-Endpunkt |
| `LMSTUDIO_API_KEY` | `lm-studio` | **echten Token eintragen!** |
| `LMSTUDIO_MODEL` | `local-model` | Fallback-Chat-Modell (LM Studio) |
| `LMSTUDIO_EMBEDDING_MODEL` | `text-embedding-nomic-embed-text-v1.5` | LM-Studio-Embeddings |
| `OLLAMA_BASE_URL` | `http://localhost:11434/v1` | Ollama-Endpunkt |
| `OLLAMA_API_KEY` / `OLLAMA_MODEL` | `ollama` / `llama3.1` | Ollama |
| `OLLAMA_EMBEDDING_MODEL` | `nomic-embed-text` | Ollama-Embeddings |
| `EMBEDDING_PROVIDER` / `EMBEDDING_MODEL` | – | Embedding-Provider/-Modell (Default = `LLM_PROVIDER`) |
| `AGENT_OVERRIDES` | `{}` | Per-Agent-Modelle (JSON) |
| `AGENT_TEMPERATURE` / `AGENT_MAX_TOKENS` | `0.2` / `4096` | Globale Agenten-Defaults |
| `DATABASE_URL` | `postgresql+psycopg2://zagent:zagent@localhost:5432/zagentsystem` | DB-Verbindung |
| `VECTOR_DIMENSION` | `1536` | Embedding-Dimension (muss zum Modell passen) |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` / `TOP_K_RESULTS` | `1000` / `200` / `5` | RAG-Parameter |
| `MAX_WORKFLOW_STEPS` / `DEFAULT_TIMEOUT_SECONDS` / `MAX_AGENT_RETRIES` | `50` / `300` / `3` | Orchestrierung |
| `LOG_LEVEL` / `LOG_FORMAT` | `INFO` / `json` | Logging |

---

## Datenbank (pgvector)

Der Vektor-Store nutzt **PostgreSQL + pgvector**. Die Vektor-Tabellen
(`langchain_pg_collection` / `langchain_pg_embedding`) legt `langchain-postgres`
automatisch an; benötigt wird nur die aktivierte `vector`-Extension. Das Docker-Image
`pgvector/pgvector:pg16` bringt die Extension mit; das Aktivieren (`CREATE EXTENSION`)
übernimmt die Migration bzw. das Verify-Skript.

Vollständigen DB-/Vektor-Pfad prüfen (unabhängig vom LLM, nutzt Stub-Embedding):

```bash
python scripts/verify_db.py
```

Prüft: Verbindung, pgvector-Extension, Tabellen-Anlage, Ingest,
Ähnlichkeitssuche und Metadaten-Filter.

---

## Starten & Verifizieren

Empfohlene Reihenfolge nach der Installation:

```bash
# 1) Datenbank hochfahren
docker compose up -d postgres

# 2) DB-/Vektor-Pfad prüfen (ohne LLM)
python scripts/verify_db.py

# 3) LLM-Anbindung live prüfen (aktiver Provider)
python scripts/smoke_llm.py --embeddings
#    gezielt einen Provider testen:
python scripts/smoke_llm.py --provider lmstudio --embeddings

# 4) Kompletten Workflow durch alle Agenten laufen lassen
python scripts/run_workflow.py
python scripts/run_workflow.py --title "Meine App" --description "Beschreibung ..."
```

Alternativ per API (siehe unten) oder über die Swagger-UI unter `/docs`.

---

## API-Referenz

Interaktive Doku: **http://localhost:8000/docs**

**Authentifizierung:** Alle Endpunkte unter `/api/v1` und `/admin` erfordern den
Header `X-API-Key` (Wert aus `API_KEY`, Default `zk-dev-key-12345`).

| Methode & Pfad                        | Beschreibung                          |
|---------------------------------------|---------------------------------------|
| `GET  /`                              | Service-Info (ungeschützt)            |
| `GET  /dashboard`                     | Lessons-Dashboard (HTML, ungeschützt) |
| `GET  /api/v1/health`                 | Health-Check (RAG-Status)             |
| `POST /api/v1/workflows`              | Neuen Workflow starten                |
| `GET  /api/v1/workflows`              | Alle Workflows auflisten              |
| `GET  /api/v1/workflows/{id}`         | Workflow-Status abrufen               |
| `GET  /api/v1/agents`                 | Verfügbare Agenten auflisten          |
| `POST /api/v1/agents/{role}/execute`  | Einzelnen Agenten direkt ausführen    |
| `POST /api/v1/rag/query`              | Semantische RAG-Suche                 |
| `POST /api/v1/rag/ingest`             | Dokument in RAG aufnehmen             |
| `DELETE /api/v1/rag/documents/{id}`   | Dokument aus RAG löschen              |
| `GET  /api/v1/lessons`                | Gelernte Lektionen (Fehler/Erfolge)   |
| `GET  /api/v1/communication/history`  | Nachrichtenverlauf des Bus            |
| `POST /admin/reset`                   | System zurücksetzen                   |
| `GET  /admin/config`                  | Konfiguration (Secrets maskiert)      |

### Beispiel: Workflow starten

```bash
curl -X POST http://localhost:8000/api/v1/workflows \
  -H "X-API-Key: zk-dev-key-12345" \
  -H "Content-Type: application/json" \
  -d '{"title": "Todo-App", "description": "Eine Todo-App mit REST-API und Web-UI, Login und Persistenz."}'
```

### Beispiel: einzelnen Agenten ausführen

```bash
curl -X POST http://localhost:8000/api/v1/agents/github/execute \
  -H "X-API-Key: zk-dev-key-12345" \
  -H "Content-Type: application/json" \
  -d '{"title": "PR-Text", "description": "Erstelle Commit-Messages und PR-Beschreibung für ein Login-Feature."}'
```

---

## Tests

```bash
# im aktivierten venv
pytest
# oder ohne Aktivierung (Windows)
.\.venv\Scripts\python.exe -m pytest -q
```

Abgedeckt sind u. a. Provider-Auflösung (alle 5 Provider), Per-Agent-Modell-Overrides,
Override-Isolation, GitHub-Agent, Registry-Vollständigkeit (jede Rolle hat einen
Agenten), Planner und API-Auth.

Lint & Typen (optional, `dev`-Extras):

```bash
ruff check app
mypy app
```

---

## Projektstruktur

```
app/
├── main.py             FastAPI-App, Lifespan, Middleware, Router
├── config.py           Zentrale Konfiguration (pydantic-settings)
├── agents/             BaseAgent + 11 Agenten + AgentRegistry
├── api/                routes, routes_admin, dashboard + Auth-Dependencies
├── communication/      Message-Bus + StatusTracker
├── db/                 PGVector-Store, DB-Manager, Migrationen
├── llm/                Provider-Factory (Chat- & Embedding-Modelle, Per-Agent)
├── models/             Pydantic-Schemas + Enums
├── orchestration/      WorkflowOrchestrator, Planner, WorkflowManager
└── rag/                RAG-Engine, Retriever, EmbeddingManager, Lessons
scripts/
├── verify_db.py        DB-/Vektor-Pfad prüfen (ohne LLM)
├── smoke_llm.py        LLM-Provider live testen
└── run_workflow.py     Kompletten Workflow-Lauf ausführen
tests/                  pytest-Suite
docker-compose.yml      PostgreSQL (pgvector) + API
Dockerfile              API-Image
```

---

## Troubleshooting

| Symptom | Ursache & Lösung |
|---------|------------------|
| **HTTP 401 „Malformed API token: lm-studio"** | LM Studio verlangt einen echten Token. In LM Studio erzeugen und in `LMSTUDIO_API_KEY` eintragen (nicht der Platzhalter). |
| **401/403 an der API** | `X-API-Key`-Header fehlt oder falsch (Wert = `API_KEY`). |
| **„Kein API-Key für Provider …"** | Cloud-Key (OpenRouter/OpenAI/Together) nicht gesetzt oder noch Platzhalter. |
| **Dimension-Mismatch / Embedding-Fehler** | `VECTOR_DIMENSION` passt nicht zum Embedding-Modell. Passenden Wert setzen (nomic = 768) und ggf. frische DB nutzen. |
| **DB nicht erreichbar** | Läuft Postgres? `docker compose up -d postgres`; `DATABASE_URL` prüfen. `scripts/verify_db.py` zeigt den Fehler. |
| **Container erreicht LM Studio/Ollama nicht** | Im Container `host.docker.internal` statt `localhost` verwenden (Basis-URL in `.env`). |
| **Modell wird ständig nachgeladen (langsam)** | Zu viele große Modelle für den VRAM. Modell-Auswahl reduzieren (siehe VRAM-Tabelle) oder `AGENT_OVERRIDES={}`. |
| **Lokales Modell nicht gefunden** | Modellname in `AGENT_OVERRIDES`/`LMSTUDIO_MODEL` muss exakt der „API model name"-Kennung in LM Studio entsprechen; Modell laden. |

---

## Roadmap

- **Phase 1 (aktuell):** beratende Agenten – Analysen, Entwürfe, Code-Vorschläge,
  Commit-/PR-Texte als strukturierter Text.
- **Phase 2 (geplant):** echte Tool-Ausführung – Dateien ins Repo schreiben,
  Commits/PRs via `git`/`gh`, Tests ausführen; beginnend beim GitHub-Agenten.

---

## Lizenz

MIT
