"""Lessons-Dashboard – schlanke, in sich geschlossene HTML-Ansicht.

Der Endpunkt liefert nur eine statische Shell (ungeschützt); die eigentlichen
Daten holt die Seite per fetch von ``/api/v1/lessons`` mit dem ``X-API-Key``
aus dem Browser-Storage. So bleibt die API-Key-Absicherung der Daten intakt,
während die Seite normal im Browser aufrufbar ist.
"""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

router = APIRouter()

_DASHBOARD_HTML = """<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ZAgentSystem – Lessons</title>
<style>
  :root{
    --bg:#f6f7f9; --card:#ffffff; --fg:#1c2024; --muted:#6b7280; --border:#e5e7eb;
    --fail:#dc2626; --fail-bg:#fee2e2; --ok:#16a34a; --ok-bg:#dcfce7; --accent:#4f46e5;
  }
  @media (prefers-color-scheme: dark){
    :root{
      --bg:#0f1115; --card:#171a21; --fg:#e6e8eb; --muted:#9aa4b2; --border:#252a33;
      --fail:#f87171; --fail-bg:#3b1d1d; --ok:#4ade80; --ok-bg:#14311f; --accent:#818cf8;
    }
  }
  *{box-sizing:border-box}
  body{margin:0;background:var(--bg);color:var(--fg);
    font:15px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
  header{padding:20px 24px;border-bottom:1px solid var(--border);
    display:flex;flex-wrap:wrap;gap:12px;align-items:center;justify-content:space-between}
  h1{font-size:20px;margin:0;display:flex;gap:8px;align-items:center}
  .controls{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
  input,select,button{font:inherit;color:var(--fg);background:var(--card);
    border:1px solid var(--border);border-radius:8px;padding:7px 10px}
  button{background:var(--accent);color:#fff;border:none;cursor:pointer;font-weight:600}
  button:hover{opacity:.9}
  main{padding:20px 24px}
  .meta{color:var(--muted);margin:0 0 14px}
  .grid{display:grid;gap:14px;grid-template-columns:repeat(auto-fill,minmax(320px,1fr))}
  .card{background:var(--card);border:1px solid var(--border);border-radius:12px;
    padding:14px 16px;overflow:hidden}
  .row{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:8px}
  .badge{font-size:12px;font-weight:700;padding:2px 8px;border-radius:999px}
  .b-fail{color:var(--fail);background:var(--fail-bg)}
  .b-ok{color:var(--ok);background:var(--ok-bg)}
  .b-role{color:var(--accent);background:transparent;border:1px solid var(--border)}
  .count{margin-left:auto;color:var(--muted);font-size:12px}
  .card pre{white-space:pre-wrap;word-break:break-word;margin:0;
    font:13px/1.5 ui-monospace,SFMono-Regular,Menlo,monospace;color:var(--fg)}
  .empty{color:var(--muted);padding:40px;text-align:center}
</style>
</head>
<body>
<header>
  <h1>🧠 Lessons-Dashboard</h1>
  <div class="controls">
    <input id="key" type="password" placeholder="X-API-Key" size="18">
    <select id="role">
      <option value="">alle Rollen</option>
      <option>orchestrator</option><option>requirements</option><option>architect</option>
      <option>frontend</option><option>backend</option><option>database</option>
      <option>devops</option><option>qa</option><option>security</option>
      <option>documentation</option><option>github</option>
    </select>
    <select id="outcome">
      <option value="">alle</option>
      <option value="failure">Fehler</option>
      <option value="success">Erfolge</option>
    </select>
    <button id="load">Laden</button>
  </div>
</header>
<main>
  <p class="meta" id="meta">Bitte API-Key eingeben und „Laden“ klicken.</p>
  <div class="grid" id="grid"></div>
</main>
<script>
  const $ = id => document.getElementById(id);
  const key = $("key"), role = $("role"), outcome = $("outcome");
  const meta = $("meta"), grid = $("grid");
  key.value = localStorage.getItem("zagent_key") || "";

  const esc = s => (s||"").replace(/[&<>]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));

  async function load(){
    localStorage.setItem("zagent_key", key.value);
    const p = new URLSearchParams();
    if(role.value) p.set("role", role.value);
    if(outcome.value) p.set("outcome", outcome.value);
    meta.textContent = "Lade …";
    grid.innerHTML = "";
    try{
      const r = await fetch("/api/v1/lessons?"+p.toString(), {headers:{"X-API-Key":key.value}});
      if(r.status===401||r.status===403){ meta.textContent="🔒 Ungültiger oder fehlender API-Key."; return; }
      if(!r.ok){ meta.textContent="Fehler: HTTP "+r.status; return; }
      const data = await r.json();
      render(data.lessons||[]);
      meta.textContent = (data.count||0) + " Lektion(en)";
    }catch(e){ meta.textContent = "Netzwerkfehler: "+e; }
  }

  function render(items){
    if(!items.length){ grid.innerHTML = '<div class="empty">Noch nichts gelernt – Lektionen entstehen, sobald Tasks fehlschlagen oder nach Retry gelingen.</div>'; return; }
    grid.innerHTML = items.map(it => {
      const m = it.metadata || {};
      const isFail = m.outcome === "failure";
      const badge = isFail ? '<span class="badge b-fail">Fehler</span>' : '<span class="badge b-ok">Erfolg</span>';
      const roleB = m.agent_role ? '<span class="badge b-role">'+esc(m.agent_role)+'</span>' : '';
      const occ = m.occurrences ? '<span class="count">'+m.occurrences+'x</span>' :
                  (m.attempts ? '<span class="count">'+m.attempts+' Versuch(e)</span>' : '');
      return '<div class="card"><div class="row">'+badge+roleB+occ+'</div><pre>'+esc(it.content)+'</pre></div>';
    }).join("");
  }

  $("load").addEventListener("click", load);
  [role,outcome].forEach(el => el.addEventListener("change", () => { if(key.value) load(); }));
  if(key.value) load();
</script>
</body>
</html>"""


@router.get(
    "/dashboard",
    response_class=HTMLResponse,
    tags=["Meta"],
    summary="Lessons-Dashboard (HTML)",
    description="Browsbare HTML-Ansicht der gelernten Lektionen (Daten via /api/v1/lessons).",
)
async def lessons_dashboard() -> HTMLResponse:
    return HTMLResponse(content=_DASHBOARD_HTML)
