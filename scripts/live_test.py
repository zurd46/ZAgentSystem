"""Umfassender Live-Test des laufenden ZAgentSystem-Servers.

Prüft alle Endpunkte, Auth, RAG-Ingest/Query und meldet PASS/FAIL je Check.
Startet KEINEN Workflow (das macht ein separater Lauf).

    python scripts/live_test.py [BASE_URL] [API_KEY]
"""

from __future__ import annotations

import sys

import httpx

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
KEY = sys.argv[2] if len(sys.argv) > 2 else "zk-dev-key-12345"
H = {"X-API-Key": KEY}

passed = 0
failed = 0
fails: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    global passed, failed
    if cond:
        passed += 1
        print(f"  ✓ {name}")
    else:
        failed += 1
        fails.append(f"{name} — {detail}")
        print(f"  ✗ {name}  [{detail}]")


with httpx.Client(timeout=240.0) as c:
    print("── Meta / ungeschützt ──")
    r = c.get(f"{BASE}/")
    check("GET /", r.status_code == 200 and "service" in r.text.lower(), f"HTTP {r.status_code}")
    r = c.get(f"{BASE}/dashboard")
    check("GET /dashboard", r.status_code == 200 and "Workflow starten" in r.text, f"HTTP {r.status_code}")
    r = c.get(f"{BASE}/dashboard/lessons")
    check("GET /dashboard/lessons", r.status_code == 200, f"HTTP {r.status_code}")
    r = c.get(f"{BASE}/docs")
    check("GET /docs", r.status_code == 200, f"HTTP {r.status_code}")

    print("── Auth ──")
    r = c.get(f"{BASE}/api/v1/agents")
    check("Ohne Key -> 401", r.status_code == 401, f"HTTP {r.status_code}")
    r = c.get(f"{BASE}/api/v1/agents", headers={"X-API-Key": "falsch"})
    check("Falscher Key -> 403", r.status_code == 403, f"HTTP {r.status_code}")

    print("── Health / Agents ──")
    r = c.get(f"{BASE}/api/v1/health", headers=H)
    check("GET /health", r.status_code == 200, f"HTTP {r.status_code}")
    j = r.json() if r.status_code == 200 else {}
    check("health.rag_initialized == True", j.get("rag_initialized") is True, str(j))
    r = c.get(f"{BASE}/api/v1/agents", headers=H)
    agents = r.json() if r.status_code == 200 else []
    check("GET /agents == 11", r.status_code == 200 and len(agents) == 11, f"{len(agents)} Agenten")
    roles = {a["role"] for a in agents}
    check("github-Agent vorhanden", "github" in roles, str(sorted(roles)))

    print("── Einzel-Agent (direct execute) ──")
    r = c.post(
        f"{BASE}/api/v1/agents/github/execute", headers=H,
        json={"title": "PR-Test", "description": "Erstelle eine Commit-Message für ein Login-Feature mit JWT."},
    )
    j = r.json() if r.status_code == 200 else {}
    check("POST /agents/github/execute", r.status_code == 200 and j.get("success") is True,
          f"HTTP {r.status_code} {str(j)[:80]}")

    print("── RAG Ingest / Query ──")
    r = c.post(f"{BASE}/api/v1/rag/ingest", headers=H,
               params={"content": "Testdokument: Der Backend-Agent nutzt FastAPI und JWT-Auth für die REST-API.",
                       "document_id": "livetest_doc"})
    check("POST /rag/ingest", r.status_code == 200, f"HTTP {r.status_code} {r.text[:80]}")
    r = c.post(f"{BASE}/api/v1/rag/query", headers=H,
               json={"query": "Womit macht das Backend die Auth?", "top_k": 3, "min_score": 0.0})
    j = r.json() if r.status_code == 200 else {}
    check("POST /rag/query liefert Treffer", r.status_code == 200 and j.get("total_found", 0) >= 1,
          f"HTTP {r.status_code} found={j.get('total_found')}")
    r = c.request("DELETE", f"{BASE}/api/v1/rag/documents/livetest_doc", headers=H)
    check("DELETE /rag/documents/{id}", r.status_code == 200, f"HTTP {r.status_code}")

    print("── Lessons / Kommunikation / Workflows-Liste ──")
    r = c.get(f"{BASE}/api/v1/lessons", headers=H)
    check("GET /lessons", r.status_code == 200 and "lessons" in r.json(), f"HTTP {r.status_code}")
    r = c.get(f"{BASE}/api/v1/communication/history", headers=H)
    check("GET /communication/history", r.status_code == 200 and isinstance(r.json(), list), f"HTTP {r.status_code}")
    r = c.get(f"{BASE}/api/v1/workflows", headers=H)
    check("GET /workflows (Liste)", r.status_code == 200 and isinstance(r.json(), list), f"HTTP {r.status_code}")

    print("── Admin ──")
    r = c.get(f"{BASE}/admin/config", headers=H)
    j = r.json() if r.status_code == 200 else {}
    check("GET /admin/config (Secrets maskiert)", r.status_code == 200 and str(j.get("api_key", "")).endswith("..."),
          f"HTTP {r.status_code}")

print("\n" + "═" * 50)
print(f"ERGEBNIS: {passed} PASS / {failed} FAIL")
if fails:
    print("Fehlgeschlagen:")
    for f in fails:
        print("  -", f)
sys.exit(1 if failed else 0)
