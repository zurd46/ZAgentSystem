"""Dashboard – Control-Panel auf einer Seite.

Zeigt alle Agenten (inkl. je Rolle konfiguriertem Modell), bietet ein
Prompt-Formular zum Starten eines Workflows und pollt den Live-Status.

Die Seite wird serverseitig gerendert und lädt ohne manuelle API-Key-Eingabe:
Der API-Key wird für dieses lokale Control-Panel in die Seite eingebettet, damit
die geschützte API automatisch aufgerufen werden kann. (Nur für den lokalen
Betrieb gedacht – die Seite ist ungeschützt erreichbar.)
"""

from __future__ import annotations

import json

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

router = APIRouter()


def _agents_data() -> list[dict]:
    from app.agents import AgentRegistry
    from app.llm.providers import resolve_agent_model

    AgentRegistry.initialize()
    out: list[dict] = []
    for a in AgentRegistry.list_agents():
        m = resolve_agent_model(a["role"])
        out.append(
            {
                "role": a["role"],
                "capabilities": a["capabilities"],
                "provider": m["provider"],
                "model": m["model"],
                "temperature": m["temperature"],
            }
        )
    # Orchestrator zuerst, dann alphabetisch – schöne, stabile Reihenfolge.
    out.sort(key=lambda x: (x["role"] != "orchestrator", x["role"]))
    return out


def _system_info() -> dict:
    from app.config import settings

    return {
        "llm_provider": settings.llm_provider,
        "embedding_provider": settings.embedding_provider or settings.llm_provider,
        "embedding_model": settings.lmstudio_embedding_model
        if (settings.embedding_provider or settings.llm_provider) == "lmstudio"
        else settings.embedding_model or "-",
        "vector_dimension": settings.vector_dimension,
    }


_HTML = r"""<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ZAgentSystem – Dashboard</title>
<style>
  :root{
    --bg:#f6f7f9; --card:#ffffff; --fg:#1c2024; --muted:#6b7280; --border:#e5e7eb;
    --fail:#dc2626; --fail-bg:#fee2e2; --ok:#16a34a; --ok-bg:#dcfce7;
    --run:#2563eb; --run-bg:#dbeafe; --idle:#9ca3af; --idle-bg:#f3f4f6;
    --plan:#d97706; --plan-bg:#fef3c7; --accent:#4f46e5;
  }
  @media (prefers-color-scheme: dark){
    :root{
      --bg:#0f1115; --card:#171a21; --fg:#e6e8eb; --muted:#9aa4b2; --border:#252a33;
      --fail:#f87171; --fail-bg:#3b1d1d; --ok:#4ade80; --ok-bg:#14311f;
      --run:#60a5fa; --run-bg:#16294d; --idle:#6b7280; --idle-bg:#1e232b;
      --plan:#fbbf24; --plan-bg:#3a2c0d; --accent:#818cf8;
    }
  }
  *{box-sizing:border-box}
  body{margin:0;background:var(--bg);color:var(--fg);
    font:15px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
  header{padding:18px 24px;border-bottom:1px solid var(--border);
    display:flex;flex-wrap:wrap;gap:12px;align-items:center;justify-content:space-between}
  h1{font-size:20px;margin:0;display:flex;gap:8px;align-items:center}
  h2{font-size:15px;text-transform:uppercase;letter-spacing:.04em;color:var(--muted);
    margin:26px 0 12px}
  .sys{display:flex;flex-wrap:wrap;gap:8px;color:var(--muted);font-size:13px}
  .pill{border:1px solid var(--border);border-radius:999px;padding:3px 10px;background:var(--card)}
  a{color:var(--accent);text-decoration:none}
  main{padding:8px 24px 48px;max-width:1200px;margin:0 auto}
  .panel{background:var(--card);border:1px solid var(--border);border-radius:12px;padding:16px}
  label{display:block;font-size:13px;color:var(--muted);margin:10px 0 4px}
  input,textarea,button{font:inherit;color:var(--fg);background:var(--bg);
    border:1px solid var(--border);border-radius:8px;padding:9px 11px;width:100%}
  textarea{resize:vertical;min-height:64px}
  .row2{display:grid;grid-template-columns:1fr 1fr;gap:12px}
  button{background:var(--accent);color:#fff;border:none;cursor:pointer;font-weight:600;width:auto;
    padding:10px 20px;margin-top:14px}
  button:hover{opacity:.92}
  button:disabled{opacity:.5;cursor:not-allowed}
  .grid{display:grid;gap:12px;grid-template-columns:repeat(auto-fill,minmax(280px,1fr))}
  .card{background:var(--card);border:1px solid var(--border);border-radius:12px;padding:14px 15px;
    border-left:4px solid var(--idle);transition:border-color .2s}
  .card.run{border-left-color:var(--run)} .card.ok{border-left-color:var(--ok)}
  .card.fail{border-left-color:var(--fail)} .card.plan{border-left-color:var(--plan)}
  .card .top{display:flex;align-items:center;gap:8px;margin-bottom:6px}
  .role{font-weight:700;font-size:15px}
  .st{margin-left:auto;font-size:11px;font-weight:700;padding:2px 8px;border-radius:999px;
    background:var(--idle-bg);color:var(--idle)}
  .st.run{background:var(--run-bg);color:var(--run)} .st.ok{background:var(--ok-bg);color:var(--ok)}
  .st.fail{background:var(--fail-bg);color:var(--fail)} .st.plan{background:var(--plan-bg);color:var(--plan)}
  .model{font:12px/1.4 ui-monospace,SFMono-Regular,Menlo,monospace;color:var(--muted);margin-bottom:8px;
    word-break:break-all}
  .caps{display:flex;flex-wrap:wrap;gap:5px}
  .cap{font-size:11px;color:var(--muted);background:var(--bg);border:1px solid var(--border);
    border-radius:6px;padding:2px 7px}
  #wfmeta{color:var(--muted);margin:0 0 10px}
  .bar{height:8px;border-radius:999px;background:var(--idle-bg);overflow:hidden;margin:6px 0 14px}
  .bar>span{display:block;height:100%;background:var(--ok);width:0;transition:width .4s}
  .empty{color:var(--muted)}
</style>
</head>
<body>
<header>
  <h1>🤖 ZAgentSystem</h1>
  <div class="sys" id="sys"></div>
  <a href="/dashboard/lessons">🧠 Lessons →</a>
</header>
<main>
  <section>
    <h2>Neuen Workflow starten</h2>
    <div class="panel">
      <label for="title">Titel</label>
      <input id="title" placeholder="z. B. Todo-App mit Authentifizierung">
      <label for="desc">Prompt / Beschreibung</label>
      <textarea id="desc" placeholder="Beschreibe das zu entwickelnde Projekt möglichst konkret …"></textarea>
      <div class="row2">
        <div><label for="ctx">Kontext (optional)</label>
          <input id="ctx" placeholder="Team, Tech-Stack, Randbedingungen"></div>
        <div><label for="reqs">Anforderungen (optional, kommagetrennt)</label>
          <input id="reqs" placeholder="Login, CRUD, REST-API"></div>
      </div>
      <button id="start">▶ Workflow starten</button>
    </div>
  </section>

  <section id="status" style="display:none">
    <h2>Workflow-Status</h2>
    <div class="panel">
      <p id="wfmeta"></p>
      <div class="bar"><span id="barfill"></span></div>
      <div class="grid" id="tasks"></div>
    </div>
  </section>

  <section>
    <h2>Agenten (<span id="acount"></span>)</h2>
    <div class="grid" id="agents"></div>
  </section>
</main>

<script>
  const API_KEY = "__APIKEY__";
  const AGENTS  = __AGENTS__;
  const SYS     = __SYSINFO__;
  const $ = id => document.getElementById(id);
  const esc = s => (s||"").replace(/[&<>]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));

  // System-Infozeile
  $("sys").innerHTML =
    '<span class="pill">LLM: '+esc(SYS.llm_provider)+'</span>'+
    '<span class="pill">Embeddings: '+esc(SYS.embedding_provider)+' · '+esc(SYS.embedding_model)+'</span>'+
    '<span class="pill">dim '+SYS.vector_dimension+'</span>';

  // Status-Mapping TaskState -> UI-Klasse
  const CLS = {in_progress:'run', reviewing:'run', assigned:'plan', pending:'plan',
               completed:'ok', failed:'fail', blocked:'fail', cancelled:'fail'};
  const LABEL = {run:'aktiv', plan:'geplant', ok:'fertig', fail:'fehler', idle:'bereit'};

  function agentCard(a, state){
    const cls = state || 'idle';
    const caps = a.capabilities.map(c=>'<span class="cap">'+esc(c)+'</span>').join('');
    return '<div class="card '+cls+'" data-role="'+esc(a.role)+'">'+
      '<div class="top"><span class="role">'+esc(a.role)+'</span>'+
      '<span class="st '+cls+'">'+LABEL[cls]+'</span></div>'+
      '<div class="model">'+esc(a.provider)+' · '+esc(a.model)+' · t='+a.temperature+'</div>'+
      '<div class="caps">'+caps+'</div></div>';
  }

  function renderAgents(stateByRole){
    stateByRole = stateByRole || {};
    $("agents").innerHTML = AGENTS.map(a => agentCard(a, stateByRole[a.role])).join('');
    $("acount").textContent = AGENTS.length;
  }
  renderAgents();

  let pollTimer = null;
  const TERMINAL = new Set(["completed","failed","cancelled"]);

  async function start(){
    const title = $("title").value.trim(), desc = $("desc").value.trim();
    if(title.length < 3 || desc.length < 10){ alert("Bitte Titel (≥3) und Beschreibung (≥10) angeben."); return; }
    $("start").disabled = true; $("start").textContent = "startet …";
    const body = {title, description: desc, context: $("ctx").value.trim(),
      requirements: $("reqs").value.split(",").map(s=>s.trim()).filter(Boolean)};
    try{
      const r = await fetch("/api/v1/workflows", {method:"POST",
        headers:{"Content-Type":"application/json","X-API-Key":API_KEY}, body:JSON.stringify(body)});
      if(!r.ok){ alert("Start fehlgeschlagen: HTTP "+r.status+" "+(await r.text())); resetBtn(); return; }
      const wf = await r.json();
      $("status").style.display = "";
      poll(wf.workflow_id);
    }catch(e){ alert("Netzwerkfehler: "+e); resetBtn(); }
  }
  function resetBtn(){ $("start").disabled=false; $("start").textContent="▶ Workflow starten"; }

  function poll(id){
    if(pollTimer) clearInterval(pollTimer);
    const tick = async () => {
      try{
        const r = await fetch("/api/v1/workflows/"+id, {headers:{"X-API-Key":API_KEY}});
        if(!r.ok) return;
        const wf = await r.json();
        render(wf);
        if(TERMINAL.has(wf.state)){ clearInterval(pollTimer); pollTimer=null; resetBtn(); }
      }catch(e){}
    };
    tick(); pollTimer = setInterval(tick, 3000);
  }

  function render(wf){
    const tasks = wf.tasks || [];
    const done = tasks.filter(t=>["completed","failed"].includes(t.state)).length;
    $("wfmeta").innerHTML = '<b>'+esc(wf.title)+'</b> — Status: '+esc(wf.state)+
      ' · '+done+'/'+tasks.length+' Tasks';
    $("barfill").style.width = tasks.length ? (100*done/tasks.length)+'%' : '0';
    // Task-Kacheln
    $("tasks").innerHTML = tasks.map(t=>{
      const cls = CLS[t.state]||'idle';
      return '<div class="card '+cls+'"><div class="top">'+
        '<span class="role">'+esc(t.assigned_role||'-')+'</span>'+
        '<span class="st '+cls+'">'+esc(t.state)+'</span></div>'+
        '<div class="model">'+esc(t.title)+'</div></div>';
    }).join('') || '<p class="empty">Planung läuft …</p>';
    // Agenten-Status je Rolle aus Tasks ableiten
    const byRole = {};
    const prio = {run:4, plan:3, fail:2, ok:1};
    for(const t of tasks){
      const cls = CLS[t.state]||'idle';
      const r = t.assigned_role; if(!r) continue;
      if(!byRole[r] || (prio[cls]||0) > (prio[byRole[r]]||0)) byRole[r]=cls;
    }
    renderAgents(byRole);
  }

  $("start").addEventListener("click", start);
</script>
</body>
</html>"""


@router.get(
    "/dashboard",
    response_class=HTMLResponse,
    tags=["Meta"],
    summary="Dashboard (Agenten-Übersicht + Workflow-Start)",
    description="Control-Panel: alle Agenten, Prompt-Eingabe und Live-Status auf einer Seite.",
)
async def dashboard() -> HTMLResponse:
    from app.config import settings

    html = (
        _HTML.replace("__AGENTS__", json.dumps(_agents_data(), ensure_ascii=False))
        .replace("__SYSINFO__", json.dumps(_system_info(), ensure_ascii=False))
        .replace("__APIKEY__", settings.api_key)
    )
    return HTMLResponse(content=html)


_LESSONS_HTML = """<!doctype html>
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
  a{color:var(--accent);text-decoration:none}
  .controls{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
  select,button{font:inherit;color:var(--fg);background:var(--card);
    border:1px solid var(--border);border-radius:8px;padding:7px 10px}
  button{background:var(--accent);color:#fff;border:none;cursor:pointer;font-weight:600}
  main{padding:20px 24px}
  .meta{color:var(--muted);margin:0 0 14px}
  .grid{display:grid;gap:14px;grid-template-columns:repeat(auto-fill,minmax(320px,1fr))}
  .card{background:var(--card);border:1px solid var(--border);border-radius:12px;padding:14px 16px}
  .row{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:8px}
  .badge{font-size:12px;font-weight:700;padding:2px 8px;border-radius:999px}
  .b-fail{color:var(--fail);background:var(--fail-bg)} .b-ok{color:var(--ok);background:var(--ok-bg)}
  .b-role{color:var(--accent);background:transparent;border:1px solid var(--border)}
  .count{margin-left:auto;color:var(--muted);font-size:12px}
  .card pre{white-space:pre-wrap;word-break:break-word;margin:0;
    font:13px/1.5 ui-monospace,SFMono-Regular,Menlo,monospace;color:var(--fg)}
  .empty{color:var(--muted);padding:40px;text-align:center}
</style>
</head>
<body>
<header>
  <h1>🧠 Lessons</h1>
  <div class="controls">
    <select id="role">
      <option value="">alle Rollen</option>
      <option>orchestrator</option><option>requirements</option><option>architect</option>
      <option>frontend</option><option>backend</option><option>database</option>
      <option>devops</option><option>qa</option><option>security</option>
      <option>documentation</option><option>github</option>
    </select>
    <select id="outcome">
      <option value="">alle</option><option value="failure">Fehler</option><option value="success">Erfolge</option>
    </select>
    <button id="load">Neu laden</button>
  </div>
  <a href="/dashboard">← Dashboard</a>
</header>
<main>
  <p class="meta" id="meta">Lade …</p>
  <div class="grid" id="grid"></div>
</main>
<script>
  const API_KEY = "__APIKEY__";
  const $ = id => document.getElementById(id);
  const role=$("role"), outcome=$("outcome"), meta=$("meta"), grid=$("grid");
  const esc = s => (s||"").replace(/[&<>]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
  async function load(){
    const p = new URLSearchParams();
    if(role.value) p.set("role", role.value);
    if(outcome.value) p.set("outcome", outcome.value);
    meta.textContent = "Lade …"; grid.innerHTML = "";
    try{
      const r = await fetch("/api/v1/lessons?"+p.toString(), {headers:{"X-API-Key":API_KEY}});
      if(!r.ok){ meta.textContent="Fehler: HTTP "+r.status; return; }
      const data = await r.json(); render(data.lessons||[]);
      meta.textContent = (data.count||0) + " Lektion(en)";
    }catch(e){ meta.textContent = "Netzwerkfehler: "+e; }
  }
  function render(items){
    if(!items.length){ grid.innerHTML='<div class="empty">Noch nichts gelernt – Lektionen entstehen bei Fehlern oder nach erfolgreichem Retry.</div>'; return; }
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
  [role,outcome].forEach(el => el.addEventListener("change", load));
  load();
</script>
</body>
</html>"""


@router.get(
    "/dashboard/lessons",
    response_class=HTMLResponse,
    tags=["Meta"],
    summary="Lessons-Dashboard (HTML)",
    description="Browsbare HTML-Ansicht der gelernten Lektionen (lädt automatisch).",
)
async def lessons_dashboard() -> HTMLResponse:
    from app.config import settings

    return HTMLResponse(content=_LESSONS_HTML.replace("__APIKEY__", settings.api_key))
