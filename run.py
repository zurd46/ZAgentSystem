"""Start-Entrypoint für den API-Server.

Setzt auf Windows die WindowsSelectorEventLoopPolicy, BEVOR uvicorn seinen
Event-Loop erzeugt – nötig, weil psycopg3-async (langchain-postgres/pgvector)
nicht mit dem ProactorEventLoop funktioniert. Auf Linux/macOS ist der
Selector-Loop ohnehin Standard, dort ändert sich nichts.

    python run.py                 # Standard: 0.0.0.0:8000
    HOST=127.0.0.1 PORT=8080 python run.py
"""

from __future__ import annotations

import asyncio
import os
import sys

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

import uvicorn  # noqa: E402


def main() -> None:
    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", "8000"))
    reload = os.getenv("RELOAD", "").lower() in ("1", "true", "yes")
    # loop="none": uvicorn richtet KEINEN eigenen Event-Loop ein und überschreibt
    # damit unsere Selector-Policy nicht (sonst erzwingt es auf Windows Proactor).
    uvicorn.run("app.main:app", host=host, port=port, loop="none", reload=reload)


if __name__ == "__main__":
    main()
