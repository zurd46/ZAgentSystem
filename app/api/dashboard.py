"""Dashboard – professionelles Control-Panel auf einer Seite.

Prompt-Eingabe zum Starten eines Workflows + Live-Board, das in Echtzeit zeigt,
welcher Agent gerade was tut (bereit → arbeitet → fertig/fehler), inkl.
Fortschritt, Laufzeit und Ausgabe-Vorschau je Agent.

Serverseitig gerendert; der API-Key wird für dieses lokale Control-Panel in die
Seite eingebettet, damit die geschützte API ohne manuelle Eingabe automatisch
aufgerufen werden kann. (Nur für den lokalen Betrieb gedacht.)
"""

from __future__ import annotations

import json

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

router = APIRouter()

# Emoji je Rolle – rein visuell fürs Dashboard.
_ICONS = {
    "orchestrator": "🎯", "requirements": "📋", "architect": "🏛️", "frontend": "🎨",
    "backend": "⚙️", "database": "🗄️", "devops": "🚀", "qa": "🧪",
    "security": "🔒", "documentation": "📖", "github": "🔀",
}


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
                "icon": _ICONS.get(a["role"], "🤖"),
                "capabilities": a["capabilities"],
                "provider": m["provider"],
                "model": m["model"],
                "temperature": m["temperature"],
            }
        )
    out.sort(key=lambda x: (x["role"] != "orchestrator", x["role"]))
    return out


def _system_info() -> dict:
    from app.config import settings

    emb_provider = settings.embedding_provider or settings.llm_provider
    return {
        "llm_provider": settings.llm_provider,
        "embedding_provider": emb_provider,
        "embedding_model": settings.lmstudio_embedding_model
        if emb_provider == "lmstudio"
        else settings.embedding_model or "-",
        "vector_dimension": settings.vector_dimension,
        "agent_count": len(_ICONS),
    }


_HTML = r"""<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ZAgentSystem · Control Center</title>
<style>
  :root{
    --bg:#f4f5f7; --panel:#ffffff; --fg:#111827; --muted:#6b7280; --border:#e5e7eb;
    --soft:#f9fafb; --accent:#4f46e5; --accent2:#7c3aed;
    --idle:#9ca3af; --idle-bg:#f3f4f6;
    --wait:#d97706; --wait-bg:#fef3c7;
    --run:#2563eb; --run-bg:#dbeafe;
    --ok:#059669; --ok-bg:#d1fae5;
    --fail:#dc2626; --fail-bg:#fee2e2;
    --shadow:0 1px 2px rgba(16,24,40,.06),0 1px 3px rgba(16,24,40,.1);
    --shadow-lg:0 10px 25px -5px rgba(16,24,40,.1),0 8px 10px -6px rgba(16,24,40,.06);
  }
  @media (prefers-color-scheme: dark){
    :root{
      --bg:#0b0d12; --panel:#141821; --fg:#e6e8ec; --muted:#8b95a5; --border:#232a36;
      --soft:#0f131a; --accent:#818cf8; --accent2:#a78bfa;
      --idle:#6b7280; --idle-bg:#1a1f28;
      --wait:#fbbf24; --wait-bg:#3a2c0d;
      --run:#60a5fa; --run-bg:#15294d;
      --ok:#34d399; --ok-bg:#0f2e22;
      --fail:#f87171; --fail-bg:#3a1d1d;
      --shadow:0 1px 3px rgba(0,0,0,.4);
      --shadow-lg:0 12px 30px rgba(0,0,0,.5);
    }
  }
  *{box-sizing:border-box}
  html,body{margin:0}
  body{background:var(--bg);color:var(--fg);
    font:15px/1.55 system-ui,-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif}
  a{color:var(--accent);text-decoration:none}
  code,.mono{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}

  header{position:sticky;top:0;z-index:10;backdrop-filter:blur(8px);
    background:color-mix(in srgb,var(--panel) 88%,transparent);
    border-bottom:1px solid var(--border);padding:12px 22px;
    display:flex;align-items:center;gap:14px;flex-wrap:wrap}
  .brand{font-size:17px;font-weight:800;letter-spacing:-.01em;display:flex;gap:9px;align-items:center}
  .brand .dot{width:9px;height:9px;border-radius:50%;background:var(--ok);box-shadow:0 0 0 3px var(--ok-bg)}
  .sys{display:flex;gap:7px;flex-wrap:wrap;margin-left:auto}
  .pill{font-size:12px;color:var(--muted);background:var(--soft);border:1px solid var(--border);
    border-radius:999px;padding:3px 11px;display:flex;gap:6px;align-items:center}
  .pill b{color:var(--fg);font-weight:600}

  main{max-width:1180px;margin:0 auto;padding:22px}
  .section-title{font-size:12px;font-weight:700;text-transform:uppercase;letter-spacing:.06em;
    color:var(--muted);margin:26px 2px 12px;display:flex;align-items:center;gap:8px}
  .section-title .n{background:var(--soft);border:1px solid var(--border);border-radius:999px;
    padding:1px 8px;font-size:11px;color:var(--muted)}

  .prompt{background:var(--panel);border:1px solid var(--border);border-radius:16px;
    padding:20px;box-shadow:var(--shadow)}
  .prompt h2{margin:0 0 4px;font-size:18px}
  .prompt .hint{color:var(--muted);font-size:13px;margin:0 0 14px}
  label{display:block;font-size:12px;font-weight:600;color:var(--muted);margin:12px 0 5px}
  input,textarea{width:100%;font:inherit;color:var(--fg);background:var(--soft);
    border:1px solid var(--border);border-radius:10px;padding:11px 13px;transition:border-color .15s,box-shadow .15s}
  input:focus,textarea:focus{outline:none;border-color:var(--accent);
    box-shadow:0 0 0 3px color-mix(in srgb,var(--accent) 20%,transparent)}
  textarea{resize:vertical;min-height:76px}
  .row2{display:grid;grid-template-columns:1fr 1fr;gap:14px}
  .actions{display:flex;gap:10px;align-items:center;margin-top:16px}
  .btn{font:inherit;font-weight:600;border:none;border-radius:10px;padding:11px 22px;cursor:pointer;
    background:linear-gradient(135deg,var(--accent),var(--accent2));color:#fff;
    box-shadow:var(--shadow);transition:transform .08s,opacity .15s}
  .btn:hover{opacity:.94} .btn:active{transform:translateY(1px)}
  .btn:disabled{opacity:.5;cursor:not-allowed}
  .btn.ghost{background:var(--soft);color:var(--fg);border:1px solid var(--border)}

  /* Workflow-Statusleiste */
  #wfbar{background:var(--panel);border:1px solid var(--border);border-radius:16px;
    padding:16px 18px;box-shadow:var(--shadow);display:none}
  .wftop{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:12px}
  .state{font-size:12px;font-weight:800;text-transform:uppercase;letter-spacing:.04em;
    padding:4px 11px;border-radius:999px;background:var(--run-bg);color:var(--run)}
  .state.completed{background:var(--ok-bg);color:var(--ok)}
  .state.failed{background:var(--fail-bg);color:var(--fail)}
  .state.planning{background:var(--wait-bg);color:var(--wait)}
  .wftitle{font-weight:700}
  .wfstat{margin-left:auto;color:var(--muted);font-size:13px;display:flex;gap:14px}
  .bar{height:9px;border-radius:999px;background:var(--idle-bg);overflow:hidden}
  .bar>i{display:block;height:100%;width:0;border-radius:999px;
    background:linear-gradient(90deg,var(--accent),var(--accent2));transition:width .5s ease}

  /* Agenten-Board */
  .grid{display:grid;gap:14px;grid-template-columns:repeat(auto-fill,minmax(268px,1fr))}
  .agent{background:var(--panel);border:1px solid var(--border);border-radius:14px;
    padding:14px 15px;box-shadow:var(--shadow);position:relative;overflow:hidden;
    transition:transform .15s,box-shadow .15s,border-color .15s}
  .agent::before{content:"";position:absolute;left:0;top:0;bottom:0;width:4px;background:var(--idle);transition:background .2s}
  .agent.wait::before{background:var(--wait)} .agent.run::before{background:var(--run)}
  .agent.ok::before{background:var(--ok)} .agent.fail::before{background:var(--fail)}
  .agent.run{border-color:color-mix(in srgb,var(--run) 45%,var(--border));box-shadow:var(--shadow-lg)}
  .agent .head{display:flex;align-items:center;gap:9px;margin-bottom:8px}
  .agent .ic{font-size:19px;line-height:1}
  .agent .role{font-weight:700;font-size:15px;text-transform:capitalize}
  .agent .badge{margin-left:auto;font-size:11px;font-weight:700;padding:3px 9px;border-radius:999px;
    background:var(--idle-bg);color:var(--idle);display:flex;align-items:center;gap:6px}
  .agent.wait .badge{background:var(--wait-bg);color:var(--wait)}
  .agent.run  .badge{background:var(--run-bg);color:var(--run)}
  .agent.ok   .badge{background:var(--ok-bg);color:var(--ok)}
  .agent.fail .badge{background:var(--fail-bg);color:var(--fail)}
  .agent .badge .led{width:7px;height:7px;border-radius:50%;background:currentColor}
  .agent.run .badge .led{animation:pulse 1s infinite}
  @keyframes pulse{0%{opacity:1;transform:scale(1)}50%{opacity:.35;transform:scale(1.5)}100%{opacity:1;transform:scale(1)}}
  .agent .model{font-size:11.5px;color:var(--muted);margin-bottom:9px;word-break:break-all}
  .agent .task{font-size:13px;color:var(--fg);min-height:18px}
  .agent .task .t{color:var(--muted)}
  .agent .foot{display:flex;align-items:center;gap:10px;margin-top:9px;font-size:12px;color:var(--muted)}
  .agent .timer{font-variant-numeric:tabular-nums}
  .agent .caps{display:flex;flex-wrap:wrap;gap:5px;margin-top:9px}
  .agent .cap{font-size:10.5px;color:var(--muted);background:var(--soft);border:1px solid var(--border);
    border-radius:6px;padding:2px 7px}
  .agent .prev{margin-top:9px;font-size:12.5px;color:var(--fg);background:var(--soft);
    border:1px solid var(--border);border-radius:9px;padding:9px 11px;max-height:0;overflow:hidden;
    transition:max-height .25s;white-space:pre-wrap;word-break:break-word}
  .agent.show .prev{max-height:280px;overflow:auto}
  .agent .more{margin-top:8px;font-size:12px;color:var(--accent);cursor:pointer;user-select:none;display:none}
  .agent.hasout .more{display:inline}
  .toast{position:fixed;bottom:20px;left:50%;transform:translateX(-50%);background:var(--panel);
    border:1px solid var(--border);border-radius:10px;padding:11px 18px;box-shadow:var(--shadow-lg);
    font-size:14px;opacity:0;transition:opacity .3s;pointer-events:none}
  .toast.show{opacity:1}
</style>
</head>
<body>
<header>
  <div class="brand"><span class="dot"></span> ZAgentSystem</div>
  <div class="sys" id="sys"></div>
  <a class="pill" href="/dashboard/lessons">🧠 Lessons</a>
  <a class="pill" href="/docs">API</a>
</header>

<main>
  <div class="prompt">
    <h2>Neuen Workflow starten</h2>
    <p class="hint">Beschreibe dein Projekt – der Orchestrator plant und delegiert an die Fachagenten.</p>
    <label for="title">Titel</label>
    <input id="title" placeholder="z. B. Todo-App mit Authentifizierung" maxlength="200">
    <label for="desc">Prompt / Beschreibung</label>
    <textarea id="desc" placeholder="Was soll gebaut werden? Möglichst konkret …"></textarea>
    <div class="row2">
      <div><label for="ctx">Kontext (optional)</label>
        <input id="ctx" placeholder="Team, Tech-Stack, Randbedingungen"></div>
      <div><label for="reqs">Anforderungen (optional, Komma)</label>
        <input id="reqs" placeholder="Login, CRUD, REST-API"></div>
    </div>
    <div class="actions">
      <button class="btn" id="start">▶ Workflow starten</button>
      <button class="btn ghost" id="demo">Beispiel einfügen</button>
    </div>
  </div>

  <div id="wfbar" style="margin-top:18px">
    <div class="wftop">
      <span class="state" id="wfstate">–</span>
      <span class="wftitle" id="wftitle"></span>
      <span class="wfstat">
        <span id="wfcount">0/0 Tasks</span>
        <span id="wftime">00:00</span>
      </span>
    </div>
    <div class="bar"><i id="wffill"></i></div>
  </div>

  <div class="section-title">Agenten <span class="n" id="acount"></span> <span id="livehint" style="margin-left:auto;color:var(--muted);font-weight:500;text-transform:none;letter-spacing:0"></span></div>
  <div class="grid" id="agents"></div>
</main>
<div class="toast" id="toast"></div>

<script>
  const API_KEY = "__APIKEY__";
  const AGENTS  = __AGENTS__;
  const SYS     = __SYSINFO__;
  const $ = id => document.getElementById(id);
  const esc = s => (s==null?"":String(s)).replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
  const pad = n => String(n).padStart(2,'0');
  const mmss = ms => { const s=Math.max(0,Math.floor(ms/1000)); return pad(Math.floor(s/60))+':'+pad(s%60); };

  $("sys").innerHTML =
    '<span class="pill">LLM <b>'+esc(SYS.llm_provider)+'</b></span>'+
    '<span class="pill">Embeddings <b>'+esc(SYS.embedding_provider)+'</b></span>'+
    '<span class="pill mono">'+esc(SYS.embedding_model)+' · '+SYS.vector_dimension+'d</span>';
  $("acount").textContent = AGENTS.length;

  // TaskState -> UI-Klasse
  const CLS = {in_progress:'run',reviewing:'run',assigned:'wait',pending:'wait',
               completed:'ok',failed:'fail',blocked:'fail',cancelled:'fail'};
  const LABEL = {run:'arbeitet',wait:'geplant',ok:'fertig',fail:'fehler',idle:'bereit'};

  // Agentenkarten initial (idle)
  function cardHTML(a){
    const caps=a.capabilities.slice(0,4).map(c=>'<span class="cap">'+esc(c)+'</span>').join('');
    return '<div class="agent idle" id="ag-'+a.role+'">'+
      '<div class="head"><span class="ic">'+a.icon+'</span>'+
        '<span class="role">'+esc(a.role)+'</span>'+
        '<span class="badge"><span class="led"></span><span class="lab">bereit</span></span></div>'+
      '<div class="model mono">'+esc(a.provider)+' · '+esc(a.model)+' · t='+a.temperature+'</div>'+
      '<div class="task"><span class="t">—</span></div>'+
      '<div class="foot"><span class="timer"></span></div>'+
      '<div class="caps">'+caps+'</div>'+
      '<div class="more">Ausgabe anzeigen ▾</div>'+
      '<div class="prev"></div></div>';
  }
  $("agents").innerHTML = AGENTS.map(cardHTML).join('');
  AGENTS.forEach(a=>{
    const el=$("ag-"+a.role);
    el.querySelector(".more").addEventListener("click",()=>{
      el.classList.toggle("show");
      el.querySelector(".more").textContent = el.classList.contains("show")?"Ausgabe ausblenden ▴":"Ausgabe anzeigen ▾";
    });
  });

  function setAgent(role, cls, taskTitle, out){
    const el=$("ag-"+role); if(!el) return;
    el.className='agent '+cls+(el.classList.contains('show')?' show':'')+(out?' hasout':'');
    el.querySelector(".badge .lab").textContent = LABEL[cls];
    el.querySelector(".task").innerHTML = taskTitle ? esc(taskTitle) : '<span class="t">—</span>';
    if(out) el.querySelector(".prev").textContent = out;
  }

  // Laufzeit-Tracking je Rolle
  const started={}, ended={};
  function tickTimers(){
    for(const a of AGENTS){
      const el=$("ag-"+a.role); if(!el) return;
      const tm=el.querySelector(".timer");
      if(started[a.role] && !ended[a.role]) tm.textContent='⏱ '+mmss(Date.now()-started[a.role]);
      else if(started[a.role] && ended[a.role]) tm.textContent='⏱ '+mmss(ended[a.role]-started[a.role]);
    }
  }

  let poll=null, wfStart=0, timer=null;
  const TERMINAL=new Set(["completed","failed","cancelled"]);

  function pickOutput(t){
    for(const v of Object.values(t.output_data||{}))
      if(typeof v==='string' && v.length>20) return v;
    if(t.output_data && t.output_data.error) return 'Fehler: '+t.output_data.error;
    return '';
  }

  async function start(){
    const title=$("title").value.trim(), desc=$("desc").value.trim();
    if(title.length<3||desc.length<10){ toast("Bitte Titel (≥3) und Beschreibung (≥10) angeben."); return; }
    $("start").disabled=true; $("start").textContent="startet …";
    // Reset Board
    started&&Object.keys(started).forEach(k=>delete started[k]);
    ended&&Object.keys(ended).forEach(k=>delete ended[k]);
    AGENTS.forEach(a=>setAgent(a.role,'idle',null,''));
    try{
      const r=await fetch("/api/v1/workflows",{method:"POST",
        headers:{"Content-Type":"application/json","X-API-Key":API_KEY},
        body:JSON.stringify({title,description:desc,context:$("ctx").value.trim(),
          requirements:$("reqs").value.split(",").map(s=>s.trim()).filter(Boolean)})});
      if(!r.ok){ toast("Start fehlgeschlagen: HTTP "+r.status); reset(); return; }
      const wf=await r.json();
      $("wfbar").style.display="block";
      $("livehint").textContent="● live";
      wfStart=Date.now();
      if(timer) clearInterval(timer);
      timer=setInterval(()=>{ tickTimers();
        if(!TERMINAL.has(cur)) $("wftime").textContent=mmss(Date.now()-wfStart); },500);
      run(wf.workflow_id);
    }catch(e){ toast("Netzwerkfehler: "+e); reset(); }
  }
  let cur="planning";
  function reset(){ $("start").disabled=false; $("start").textContent="▶ Workflow starten"; }

  function run(id){
    if(poll) clearInterval(poll);
    const tick=async()=>{
      try{
        const r=await fetch("/api/v1/workflows/"+id,{headers:{"X-API-Key":API_KEY}});
        if(!r.ok) return;
        render(await r.json());
      }catch(e){}
    };
    tick(); poll=setInterval(tick,1500);
  }

  function render(wf){
    cur=wf.state;
    const tasks=wf.tasks||[];
    const done=tasks.filter(t=>["completed","failed"].includes(t.state)).length;
    $("wfstate").className="state "+(wf.state||"");
    $("wfstate").textContent=wf.state;
    $("wftitle").textContent=wf.title;
    $("wfcount").textContent=done+"/"+tasks.length+" Tasks";
    $("wffill").style.width=tasks.length?(100*done/tasks.length)+"%":"0";

    // Agenten je Rolle aktualisieren (höchste Priorität gewinnt)
    const prio={run:4,wait:3,fail:2,ok:1}, best={};
    for(const t of tasks){
      const role=t.assigned_role; if(!role) continue;
      const cls=CLS[t.state]||'idle';
      if(!best[role]||(prio[cls]||0)>(prio[best[role].cls]||0)) best[role]={cls,t};
    }
    for(const a of AGENTS){
      const b=best[a.role];
      if(!b){ setAgent(a.role,'idle',null,''); continue; }
      const cls=b.cls, out=pickOutput(b.t);
      if(cls==='run' && !started[a.role]) started[a.role]=Date.now();
      if((cls==='ok'||cls==='fail') && !ended[a.role]){ if(!started[a.role]) started[a.role]=Date.now(); ended[a.role]=Date.now(); }
      const label = cls==='ok' ? (b.t.title) : (b.t.title);
      setAgent(a.role,cls,b.t.title,out);
    }
    tickTimers();

    if(TERMINAL.has(wf.state)){
      clearInterval(poll); poll=null; if(timer){clearInterval(timer);}
      $("wftime").textContent=mmss((Date.now()-wfStart));
      $("livehint").textContent = wf.state==='completed' ? "✓ abgeschlossen" : "✗ beendet ("+wf.state+")";
      reset();
      const ok=tasks.filter(t=>t.state==='completed').length;
      toast("Workflow "+wf.state+" · "+ok+"/"+tasks.length+" Tasks erfolgreich");
    }
  }

  let toastT=null;
  function toast(msg){ const t=$("toast"); t.textContent=msg; t.classList.add("show");
    if(toastT) clearTimeout(toastT); toastT=setTimeout(()=>t.classList.remove("show"),4200); }

  $("start").addEventListener("click",start);
  $("demo").addEventListener("click",()=>{
    $("title").value="Todo-App mit Authentifizierung";
    $("desc").value="Web-App: Nutzer registrieren/einloggen und verwalten persönliche Todo-Listen (CRUD). REST-API-Backend, einfaches Frontend, persistente Speicherung.";
    $("ctx").value="Kleines Team, Python/FastAPI + React, Docker.";
    $("reqs").value="Registrierung/Login, Todo CRUD, REST-API, Persistenz";
  });
</script>
</body>
</html>"""


@router.get(
    "/dashboard",
    response_class=HTMLResponse,
    tags=["Meta"],
    summary="Dashboard (Prompt + Live-Agentenaktivität)",
    description="Control-Panel: Prompt eingeben und live sehen, welcher Agent was tut.",
)
async def dashboard() -> HTMLResponse:
    from app.config import settings

    html = (
        _HTML.replace("__AGENTS__", json.dumps(_agents_data(), ensure_ascii=False))
        .replace("__SYSINFO__", json.dumps(_system_info(), ensure_ascii=False))
        .replace("__APIKEY__", settings.api_key)
    )
    return HTMLResponse(content=html)


_LESSONS_HTML = r"""<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ZAgentSystem · Lessons</title>
<style>
  :root{--bg:#f4f5f7;--panel:#fff;--fg:#111827;--muted:#6b7280;--border:#e5e7eb;--soft:#f9fafb;
    --fail:#dc2626;--fail-bg:#fee2e2;--ok:#059669;--ok-bg:#d1fae5;--accent:#4f46e5}
  @media (prefers-color-scheme:dark){:root{--bg:#0b0d12;--panel:#141821;--fg:#e6e8ec;--muted:#8b95a5;
    --border:#232a36;--soft:#0f131a;--fail:#f87171;--fail-bg:#3a1d1d;--ok:#34d399;--ok-bg:#0f2e22;--accent:#818cf8}}
  *{box-sizing:border-box} body{margin:0;background:var(--bg);color:var(--fg);
    font:15px/1.55 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
  a{color:var(--accent);text-decoration:none}
  header{padding:14px 22px;border-bottom:1px solid var(--border);display:flex;gap:12px;
    align-items:center;flex-wrap:wrap;background:var(--panel)}
  h1{font-size:17px;margin:0;font-weight:800}
  .controls{display:flex;gap:8px;flex-wrap:wrap;margin-left:auto}
  select,button{font:inherit;color:var(--fg);background:var(--soft);border:1px solid var(--border);
    border-radius:9px;padding:7px 11px} button{background:var(--accent);color:#fff;border:none;
    cursor:pointer;font-weight:600}
  main{padding:22px;max-width:1180px;margin:0 auto}
  .meta{color:var(--muted);margin:0 0 14px}
  .grid{display:grid;gap:14px;grid-template-columns:repeat(auto-fill,minmax(320px,1fr))}
  .card{background:var(--panel);border:1px solid var(--border);border-radius:12px;padding:14px 16px}
  .row{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:8px}
  .badge{font-size:12px;font-weight:700;padding:2px 9px;border-radius:999px}
  .b-fail{color:var(--fail);background:var(--fail-bg)} .b-ok{color:var(--ok);background:var(--ok-bg)}
  .b-role{color:var(--accent);background:transparent;border:1px solid var(--border)}
  .count{margin-left:auto;color:var(--muted);font-size:12px}
  pre{white-space:pre-wrap;word-break:break-word;margin:0;font:13px/1.5 ui-monospace,Menlo,monospace}
  .empty{color:var(--muted);padding:40px;text-align:center}
</style>
</head>
<body>
<header>
  <h1>🧠 Lessons</h1>
  <div class="controls">
    <select id="role"><option value="">alle Rollen</option>
      <option>orchestrator</option><option>requirements</option><option>architect</option>
      <option>frontend</option><option>backend</option><option>database</option>
      <option>devops</option><option>qa</option><option>security</option>
      <option>documentation</option><option>github</option></select>
    <select id="outcome"><option value="">alle</option>
      <option value="failure">Fehler</option><option value="success">Erfolge</option></select>
    <button id="load">Neu laden</button>
  </div>
  <a href="/dashboard">← Dashboard</a>
</header>
<main><p class="meta" id="meta">Lade …</p><div class="grid" id="grid"></div></main>
<script>
  const API_KEY="__APIKEY__"; const $=id=>document.getElementById(id);
  const role=$("role"),outcome=$("outcome"),meta=$("meta"),grid=$("grid");
  const esc=s=>(s||"").replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
  async function load(){
    const p=new URLSearchParams(); if(role.value)p.set("role",role.value); if(outcome.value)p.set("outcome",outcome.value);
    meta.textContent="Lade …"; grid.innerHTML="";
    try{ const r=await fetch("/api/v1/lessons?"+p,{headers:{"X-API-Key":API_KEY}});
      if(!r.ok){meta.textContent="Fehler: HTTP "+r.status;return;}
      const d=await r.json(); render(d.lessons||[]); meta.textContent=(d.count||0)+" Lektion(en)";
    }catch(e){meta.textContent="Netzwerkfehler: "+e;}
  }
  function render(items){
    if(!items.length){grid.innerHTML='<div class="empty">Noch nichts gelernt – Lektionen entstehen bei Fehlern oder nach erfolgreichem Retry.</div>';return;}
    grid.innerHTML=items.map(it=>{const m=it.metadata||{};const f=m.outcome==="failure";
      const b=f?'<span class="badge b-fail">Fehler</span>':'<span class="badge b-ok">Erfolg</span>';
      const rb=m.agent_role?'<span class="badge b-role">'+esc(m.agent_role)+'</span>':'';
      const oc=m.occurrences?'<span class="count">'+m.occurrences+'x</span>':(m.attempts?'<span class="count">'+m.attempts+' Versuch(e)</span>':'');
      return '<div class="card"><div class="row">'+b+rb+oc+'</div><pre>'+esc(it.content)+'</pre></div>';}).join("");
  }
  $("load").addEventListener("click",load); [role,outcome].forEach(el=>el.addEventListener("change",load)); load();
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
