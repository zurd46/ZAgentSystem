"""In-Process Rate-Limiting (Sliding-Window) als FastAPI-Dependency.

Schützt die API vor Missbrauch/Kostenexplosion (jeder Workflow triggert bezahlte
LLM-Calls). Der Zähler läuft **pro Prozess** – für horizontal skalierte Deploys
(mehrere Worker/Instanzen) gehört das Limit später nach Redis. Für Single-Worker-
Betrieb ist das eine echte, wirksame Schranke.

Schlüssel = API-Key (falls vorhanden) sonst Client-IP.
"""

from __future__ import annotations

import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status

from app.config import settings

# Client-Kennung -> Zeitstempel der letzten Requests im Fenster.
_hits: dict[str, deque[float]] = defaultdict(deque)


def _client_id(request: Request) -> str:
    key = request.headers.get(settings.api_key_header)
    if key:
        # Nur ein Präfix als Kennung – der volle Key landet nie in Speicher/Logs.
        return f"key:{key[:16]}"
    client = request.client
    return f"ip:{client.host if client else 'unknown'}"


def reset() -> None:
    """Zustand leeren (v. a. für Tests)."""
    _hits.clear()


async def rate_limiter(request: Request) -> None:
    """Wirft 429, wenn ein Client sein Anfragebudget im Zeitfenster überschreitet."""
    if not settings.rate_limit_enabled:
        return

    now = time.monotonic()
    window = max(1, settings.rate_limit_window_seconds)
    limit = max(1, settings.rate_limit_requests)
    cid = _client_id(request)

    dq = _hits[cid]
    cutoff = now - window
    while dq and dq[0] <= cutoff:
        dq.popleft()

    if len(dq) >= limit:
        retry_after = int(window - (now - dq[0])) + 1
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate-Limit überschritten ({limit} Anfragen/{window}s).",
            headers={"Retry-After": str(max(1, retry_after))},
        )

    dq.append(now)

    # Speicher-Housekeeping: leere Deques gelegentlich entfernen, damit die Map
    # bei vielen kurzlebigen Clients nicht unbegrenzt wächst.
    if len(_hits) > 4096:
        for k in [k for k, v in list(_hits.items()) if not v]:
            _hits.pop(k, None)
