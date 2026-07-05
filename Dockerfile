# ── Stage 1: Build-Umgebung (Wheels bauen) ────────────────────────────────
FROM python:3.11-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN apt-get update && \
    apt-get install -y --no-install-recommends gcc libpq-dev && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /build

# Exakt reproduzierbar aus dem Lockfile installieren.
COPY requirements.lock .
RUN pip install --prefix=/install -r requirements.lock

# ── Stage 2: Schlanke Runtime (ohne Compiler/Header) ───────────────────────
FROM python:3.11-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    ENVIRONMENT=production

# Nur die Runtime-Bibliothek von libpq (kein -dev, kein gcc) -> kleineres Image,
# geringere Angriffsfläche.
RUN apt-get update && \
    apt-get install -y --no-install-recommends libpq5 && \
    rm -rf /var/lib/apt/lists/*

# Nicht-Root-Benutzer.
RUN useradd --create-home --uid 10001 appuser

WORKDIR /app

# Installierte Pakete aus dem Builder übernehmen.
COPY --from=builder /install /usr/local

COPY --chown=appuser:appuser . .

USER appuser

EXPOSE 8000

# Liveness-Probe (nutzt den ungeschützten /livez-Endpunkt).
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/livez', timeout=3).status==200 else 1)"

# 1 Worker: Bus/Status/Orchestrator halten Zustand in-process. Horizontal
# skalieren (mehrere Worker/Instanzen) erst mit externem Queue/Redis-Backend.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
