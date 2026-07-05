"""Dashboard – benutzerfreundliches Control-Panel auf einer Seite.

- Prompt-Eingabe zum Starten eines Workflows
- Live-Board: zeigt in Echtzeit, welcher Agent gerade was tut
- Verlauf: alle bisherigen Workflows mit vollständigen Details (jeder Task +
  komplette Ausgabe), ausklappbar

Serverseitig gerendert; der API-Key wird für dieses lokale Control-Panel in die
Seite eingebettet, damit die geschützte API ohne manuelle Eingabe automatisch
aufgerufen werden kann. (Nur für den lokalen Betrieb gedacht.)
"""

from __future__ import annotations

import json

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

router = APIRouter()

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
        out.append({
            "role": a["role"], "icon": _ICONS.get(a["role"], "🤖"),
            "capabilities": a["capabilities"], "provider": m["provider"],
            "model": m["model"], "temperature": m["temperature"],
        })
    out.sort(key=lambda x: (x["role"] != "orchestrator", x["role"]))
    return out


def _system_info() -> dict:
    from app.config import settings

    emb = settings.embedding_provider or settings.llm_provider
    return {
        "llm_provider": settings.llm_provider, "embedding_provider": emb,
        "embedding_model": settings.lmstudio_embedding_model if emb == "lmstudio"
        else settings.embedding_model or "-",
        "vector_dimension": settings.vector_dimension, "agent_count": len(_ICONS),
    }


_HTML = r"""<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ZAgentSystem · Control Center</title>
<style>
  :root{
    --bg:#f5f6f9;--bg-grad:radial-gradient(1200px 500px at 15% -10%,#eef1ff 0%,transparent 55%),radial-gradient(1000px 500px at 100% 0%,#f3ecff 0%,transparent 50%);
    --panel:#ffffff;--panel-2:#fbfbfd;--fg:#0f172a;--muted:#64748b;--faint:#94a3b8;
    --border:#e7e9ef;--border-soft:#eef0f4;--soft:#f6f7fa;
    --accent:#6366f1;--accent-2:#8b5cf6;--accent-soft:#eef2ff;
    --idle:#94a3b8;--idle-bg:#f1f5f9;--wait:#d97706;--wait-bg:#fef3c7;
    --run:#2563eb;--run-bg:#dbeafe;--ok:#059669;--ok-bg:#d1fae5;--fail:#dc2626;--fail-bg:#fee2e2;
    --radius:20px;--radius-md:14px;--radius-sm:10px;
    --shadow-sm:0 1px 2px rgba(15,23,42,.04),0 1px 3px rgba(15,23,42,.06);
    --shadow:0 6px 16px -6px rgba(15,23,42,.12),0 3px 8px -4px rgba(15,23,42,.06);
    --shadow-lg:0 24px 48px -16px rgba(79,70,229,.22),0 8px 20px -8px rgba(15,23,42,.14);
  }
  @media (prefers-color-scheme:dark){:root{
    --bg:#0a0c11;--bg-grad:radial-gradient(1200px 500px at 15% -10%,#161a33 0%,transparent 55%),radial-gradient(1000px 500px at 100% 0%,#1c1430 0%,transparent 50%);
    --panel:#141821;--panel-2:#11151d;--fg:#e8eaf0;--muted:#8b95a5;--faint:#5b6675;
    --border:#242b38;--border-soft:#1c222d;--soft:#0f131b;
    --accent:#818cf8;--accent-2:#a78bfa;--accent-soft:#1a1f33;
    --idle:#64748b;--idle-bg:#1a202b;--wait:#fbbf24;--wait-bg:#3a2c0d;
    --run:#60a5fa;--run-bg:#15294d;--ok:#34d399;--ok-bg:#0f2e22;--fail:#f87171;--fail-bg:#3a1d1d;
    --shadow-sm:0 1px 3px rgba(0,0,0,.4);
    --shadow:0 8px 22px -8px rgba(0,0,0,.6);
    --shadow-lg:0 24px 50px -16px rgba(0,0,0,.7);}}
  *{box-sizing:border-box} html,body{margin:0}
  body{background:var(--bg);background-image:var(--bg-grad);background-attachment:fixed;color:var(--fg);
    font:15px/1.55 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;-webkit-font-smoothing:antialiased}
  a{color:var(--accent);text-decoration:none} .mono{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}

  /* ---------- Header ---------- */
  header{position:sticky;top:0;z-index:30;backdrop-filter:blur(14px) saturate(1.4);
    background:color-mix(in srgb,var(--panel) 78%,transparent);border-bottom:1px solid var(--border);
    padding:12px 24px;display:flex;align-items:center;gap:16px;flex-wrap:wrap}
  .brand{font-size:16px;font-weight:800;letter-spacing:-.01em;display:flex;gap:10px;align-items:center}
  .brand .logo{width:26px;height:26px;border-radius:8px;display:grid;place-items:center;font-size:15px;
    background:linear-gradient(135deg,var(--accent),var(--accent-2));box-shadow:0 3px 8px -2px color-mix(in srgb,var(--accent) 60%,transparent)}
  .brand .dot{width:8px;height:8px;border-radius:50%;background:var(--ok);box-shadow:0 0 0 3px var(--ok-bg);animation:beat 2.4s infinite}
  @keyframes beat{0%,100%{opacity:1}50%{opacity:.55}}
  nav{display:flex;gap:2px;margin-left:4px}
  nav a{font-size:13px;font-weight:500;color:var(--muted);padding:7px 12px;border-radius:9px;transition:.15s}
  nav a:hover{background:var(--soft);color:var(--fg)}
  .sys{display:flex;gap:7px;flex-wrap:wrap;margin-left:auto}
  .pill{display:inline-flex;align-items:center;gap:6px;font-size:12px;color:var(--muted);background:var(--soft);
    border:1px solid var(--border);border-radius:999px;padding:4px 11px} .pill b{color:var(--fg);font-weight:600}

  main{max-width:1200px;margin:0 auto;padding:26px 24px 60px}
  .sec{margin-top:34px} .sec:first-child{margin-top:16px}
  .sechead{display:flex;align-items:center;gap:10px;margin:0 4px 14px}
  .sechead h2{font-size:15px;margin:0;font-weight:700;letter-spacing:-.01em}
  .sechead .desc{color:var(--muted);font-size:13px}
  .sechead .sp{margin-left:auto}
  .n{background:var(--accent-soft);color:var(--accent);border-radius:999px;padding:2px 9px;font-size:12px;font-weight:700}

  /* ---------- Buttons ---------- */
  .btn{font:inherit;font-size:14px;font-weight:600;border:none;border-radius:11px;padding:11px 20px;cursor:pointer;
    display:inline-flex;align-items:center;gap:7px;background:linear-gradient(135deg,var(--accent),var(--accent-2));
    color:#fff;box-shadow:0 6px 16px -6px color-mix(in srgb,var(--accent) 70%,transparent);transition:transform .1s,box-shadow .15s,opacity .15s}
  .btn:hover{transform:translateY(-1px);box-shadow:0 10px 22px -8px color-mix(in srgb,var(--accent) 75%,transparent)}
  .btn:active{transform:translateY(0)} .btn:disabled{opacity:.55;cursor:not-allowed;transform:none;box-shadow:none}
  .btn.ghost{background:var(--panel);color:var(--fg);border:1px solid var(--border);box-shadow:var(--shadow-sm)}
  .btn.ghost:hover{background:var(--soft);box-shadow:var(--shadow-sm)}
  .btn.sm{padding:8px 13px;font-size:13px;border-radius:9px}

  /* ---------- Composer ---------- */
  .composer{background:var(--panel);border:1px solid var(--border);border-radius:var(--radius);box-shadow:var(--shadow);
    padding:6px;position:relative;overflow:hidden}
  .composer::before{content:"";position:absolute;inset:0 0 auto 0;height:3px;background:linear-gradient(90deg,var(--accent),var(--accent-2))}
  .c-title{width:100%;font:inherit;font-size:17px;font-weight:600;color:var(--fg);background:transparent;border:none;
    padding:18px 20px 6px;letter-spacing:-.01em}
  .c-title::placeholder{color:var(--faint);font-weight:500}
  .c-title:focus{outline:none}
  .c-desc{width:100%;font:inherit;font-size:15px;color:var(--fg);background:transparent;border:none;resize:vertical;
    min-height:78px;padding:4px 20px 14px}
  .c-desc::placeholder{color:var(--faint)}
  .c-desc:focus{outline:none}
  .c-opts{display:grid;grid-template-columns:1fr 1fr;gap:1px;background:var(--border-soft);border-top:1px solid var(--border-soft)}
  @media(max-width:640px){.c-opts{grid-template-columns:1fr}}
  .opt{background:var(--panel);padding:12px 20px}
  .opt label{display:block;font-size:11px;font-weight:600;color:var(--faint);text-transform:uppercase;letter-spacing:.04em;margin-bottom:5px}
  .opt input{width:100%;font:inherit;font-size:14px;color:var(--fg);background:transparent;border:none;padding:0}
  .opt input::placeholder{color:var(--faint)} .opt input:focus{outline:none}
  .c-foot{display:flex;align-items:center;gap:10px;padding:14px 16px 14px 20px;border-top:1px solid var(--border-soft);flex-wrap:wrap}
  .c-hint{font-size:12.5px;color:var(--muted)} .c-foot .sp{margin-left:auto}

  /* ---------- Live-Workflow-Bar ---------- */
  #wfbar{background:var(--panel);border:1px solid var(--border);border-radius:var(--radius-md);padding:16px 18px;
    box-shadow:var(--shadow);display:none;margin-top:16px}
  .wftop{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:13px}
  #wftitle{font-weight:700;letter-spacing:-.01em}
  .wfstat{margin-left:auto;color:var(--muted);font-size:13px;display:flex;gap:16px;align-items:center}
  .wfstat .mono{color:var(--fg);font-weight:600}
  .bar{height:8px;border-radius:999px;background:var(--idle-bg);overflow:hidden}
  .bar>i{display:block;height:100%;width:0;border-radius:999px;
    background:linear-gradient(90deg,var(--accent),var(--accent-2));transition:width .5s ease;
    background-size:200% 100%;animation:flow 2s linear infinite}
  @keyframes flow{to{background-position:200% 0}}

  /* ---------- Status-Badge (zentral) ---------- */
  .badge{display:inline-flex;align-items:center;gap:6px;font-size:11px;font-weight:700;letter-spacing:.03em;
    text-transform:uppercase;padding:4px 10px;border-radius:999px;background:var(--idle-bg);color:var(--idle);white-space:nowrap}
  .badge .led{width:6px;height:6px;border-radius:50%;background:currentColor;flex:none}
  .state{font-size:11px;font-weight:800;text-transform:uppercase;letter-spacing:.04em;padding:5px 11px;border-radius:999px;
    display:inline-flex;align-items:center;gap:6px;background:var(--run-bg);color:var(--run)}
  .state::before{content:"";width:6px;height:6px;border-radius:50%;background:currentColor}
  .state.completed{background:var(--ok-bg);color:var(--ok)} .state.failed,.state.cancelled{background:var(--fail-bg);color:var(--fail)}
  .state.planning{background:var(--wait-bg);color:var(--wait)} .state.in_progress{background:var(--run-bg);color:var(--run)}

  /* ---------- Agenten-Grid ---------- */
  .grid{display:grid;gap:14px;grid-template-columns:repeat(auto-fill,minmax(262px,1fr))}
  #livehint{font-size:12.5px;font-weight:600;color:var(--muted);display:inline-flex;align-items:center;gap:6px}
  #livehint.live{color:var(--run)}
  .agent{background:var(--panel);border:1px solid var(--border);border-radius:var(--radius-md);padding:15px 16px;
    box-shadow:var(--shadow-sm);position:relative;overflow:hidden;transition:box-shadow .18s,border-color .18s,transform .18s}
  .agent:hover{transform:translateY(-2px);box-shadow:var(--shadow)}
  .agent::before{content:"";position:absolute;left:0;top:0;bottom:0;width:3px;background:var(--idle);transition:background .25s}
  .agent.wait::before{background:var(--wait)} .agent.run::before{background:var(--run)}
  .agent.ok::before{background:var(--ok)} .agent.fail::before{background:var(--fail)}
  .agent.run{border-color:color-mix(in srgb,var(--run) 40%,var(--border));box-shadow:var(--shadow)}
  .ahead{display:flex;align-items:flex-start;gap:11px}
  .agent .ic{font-size:20px;width:38px;height:38px;flex:none;display:grid;place-items:center;border-radius:11px;
    background:var(--soft);border:1px solid var(--border-soft)}
  .agent .who{min-width:0;flex:1}
  .agent .role{display:block;font-weight:700;font-size:14px;text-transform:capitalize;letter-spacing:-.01em}
  .agent .model{display:block;font-size:11px;color:var(--faint);margin-top:2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .agent .badge{margin-top:1px}
  .agent.wait .badge{background:var(--wait-bg);color:var(--wait)} .agent.run .badge{background:var(--run-bg);color:var(--run)}
  .agent.ok .badge{background:var(--ok-bg);color:var(--ok)} .agent.fail .badge{background:var(--fail-bg);color:var(--fail)}
  .agent.run .badge .led{animation:pulse 1s infinite}
  @keyframes pulse{0%{opacity:1;transform:scale(1)}50%{opacity:.3;transform:scale(1.6)}100%{opacity:1}}
  .agent .task{font-size:13px;margin-top:12px;min-height:19px;color:var(--fg)}
  .agent .task .t{color:var(--faint)}
  .agent .caps{display:flex;flex-wrap:wrap;gap:5px;margin-top:11px}
  .agent .cap{font-size:10.5px;font-weight:500;color:var(--muted);background:var(--soft);border:1px solid var(--border-soft);
    border-radius:6px;padding:2px 7px}
  .agent .foot{display:flex;align-items:center;gap:12px;margin-top:11px;font-size:11.5px;color:var(--faint)}
  .agent .foot .timer{margin-left:auto}
  .agent .more{margin-top:11px;font-size:12px;font-weight:600;color:var(--accent);cursor:pointer;display:none}
  .agent.hasout .more{display:inline-block}
  .agent .prev{margin-top:10px;font-size:12.5px;background:var(--soft);border:1px solid var(--border-soft);border-radius:10px;
    padding:0 12px;max-height:0;overflow:hidden;transition:max-height .28s,padding .28s;white-space:pre-wrap;word-break:break-word;line-height:1.5}
  .agent.show .prev{max-height:320px;overflow:auto;padding:11px 12px}
  /* Live-Status: klare, animierte Zustände */
  .agent.run{background:linear-gradient(180deg,color-mix(in srgb,var(--run) 7%,var(--panel)),var(--panel));
    border-color:color-mix(in srgb,var(--run) 45%,var(--border));box-shadow:0 8px 24px -10px color-mix(in srgb,var(--run) 55%,transparent)}
  .agent.run::after{content:"";position:absolute;left:0;right:0;bottom:0;height:3px;
    background:linear-gradient(90deg,transparent,var(--run),transparent);background-size:220% 100%;animation:shimmer 1.3s linear infinite}
  @keyframes shimmer{0%{background-position:220% 0}100%{background-position:-220% 0}}
  .agent.ok{background:linear-gradient(180deg,color-mix(in srgb,var(--ok) 5%,var(--panel)),var(--panel))}
  .agent.fail{background:linear-gradient(180deg,color-mix(in srgb,var(--fail) 6%,var(--panel)),var(--panel))}
  .agent .ic{transition:background .25s,transform .25s}
  .agent.run .ic{background:var(--run-bg);border-color:transparent;animation:bob 1.6s ease-in-out infinite}
  .agent.ok .ic{background:var(--ok-bg);border-color:transparent}
  .agent.fail .ic{background:var(--fail-bg);border-color:transparent}
  @keyframes bob{0%,100%{transform:translateY(0)}50%{transform:translateY(-3px)}}
  .agent .badge{display:inline-flex;align-items:center;gap:6px;font-size:11px;font-weight:700;
    padding:3px 10px;border-radius:999px;background:var(--idle-bg);color:var(--idle);text-transform:uppercase;letter-spacing:.03em}
  .agent .badge .led{width:7px;height:7px;border-radius:50%;background:currentColor}

  /* ---------- Verlauf ---------- */
  .hist{background:var(--panel);border:1px solid var(--border);border-radius:var(--radius-md);box-shadow:var(--shadow-sm);
    margin-bottom:12px;overflow:hidden;transition:box-shadow .18s}
  .hist.open{box-shadow:var(--shadow)}
  .histhead{display:flex;align-items:center;gap:12px;padding:15px 18px;cursor:pointer;user-select:none;transition:background .15s}
  .histhead:hover{background:var(--soft)}
  .histhead .ttl{font-weight:700;letter-spacing:-.01em} .histhead .meta{margin-left:auto;color:var(--muted);font-size:12.5px;
    display:flex;gap:14px;flex-wrap:wrap;align-items:center}
  .chev{transition:transform .2s;color:var(--faint);font-size:12px} .hist.open .chev{transform:rotate(90deg)}
  .histbody{display:none;border-top:1px solid var(--border-soft);padding:6px 18px 16px} .hist.open .histbody{display:block}
  .genbar{background:var(--accent-soft);border:1px solid var(--border);border-radius:10px;padding:10px 12px;margin:10px 0 14px;display:flex;flex-wrap:wrap;gap:10px;align-items:center}
  .genbar b{color:var(--accent)}
  .genlist{width:100%;display:flex;flex-wrap:wrap;gap:6px;margin-top:2px}
  .genlist code{font-size:11.5px;background:var(--panel);border:1px solid var(--border);border-radius:6px;padding:2px 7px;color:var(--muted);font-family:ui-monospace,Menlo,monospace}
  .tk{border-bottom:1px solid var(--border-soft);padding:13px 0} .tk:last-child{border-bottom:none}
  .tk .tkhead{display:flex;align-items:center;gap:9px;margin-bottom:8px}
  .tk .tkhead .ic{font-size:15px} .tk .tkhead .r{font-weight:600;text-transform:capitalize} .tk .tkhead .tt{color:var(--muted);font-size:13px}
  .tag{font-size:10.5px;font-weight:700;padding:3px 9px;border-radius:999px;text-transform:uppercase;letter-spacing:.02em}
  .tag.completed{background:var(--ok-bg);color:var(--ok)} .tag.failed{background:var(--fail-bg);color:var(--fail)}
  .tag.in_progress,.tag.reviewing{background:var(--run-bg);color:var(--run)} .tag.pending,.tag.assigned{background:var(--wait-bg);color:var(--wait)}
  .tk pre{white-space:pre-wrap;word-break:break-word;margin:0;font:12.5px/1.55 ui-monospace,Menlo,monospace;
    background:var(--soft);border:1px solid var(--border-soft);border-radius:10px;padding:12px;max-height:340px;overflow:auto}
  .noout{color:var(--faint);font-size:13px}
  .empty{color:var(--muted);text-align:center;padding:40px 20px;border:1px dashed var(--border);border-radius:var(--radius-md);background:var(--panel-2)}
  .empty .big{font-size:26px;display:block;margin-bottom:8px}

  .toast{position:fixed;bottom:24px;left:50%;transform:translateX(-50%) translateY(8px);background:var(--panel);
    border:1px solid var(--border);border-radius:12px;padding:12px 20px;box-shadow:var(--shadow-lg);font-size:14px;font-weight:500;
    opacity:0;transition:opacity .3s,transform .3s;pointer-events:none;z-index:60}
  .toast.show{opacity:1;transform:translateX(-50%) translateY(0)}
</style>
</head>
<body>
<header>
  <div class="brand"><span class="logo">Z</span><span class="dot"></span> ZAgentSystem</div>
  <nav>
    <a href="#neu">Neuer Workflow</a>
    <a href="#verlauf">Verlauf</a>
    <a href="/dashboard/lessons">Lessons</a>
    <a href="/docs">API</a>
  </nav>
  <div class="sys" id="sys"></div>
</header>

<main>
  <section class="sec" id="neu">
    <div class="sechead"><h2>Neuen Workflow starten</h2>
      <span class="desc">Beschreibe dein Projekt – der Orchestrator plant und verteilt an die Fachagenten.</span></div>

    <div class="composer">
      <input id="title" class="c-title" placeholder="Projekttitel – z. B. Todo-App mit Authentifizierung" maxlength="200">
      <textarea id="desc" class="c-desc" placeholder="Was soll gebaut werden? Je konkreter, desto besser."></textarea>
      <div class="c-opts">
        <div class="opt"><label for="ctx">Kontext</label>
          <input id="ctx" placeholder="Team, Tech-Stack, Randbedingungen (optional)"></div>
        <div class="opt"><label for="reqs">Anforderungen</label>
          <input id="reqs" placeholder="Login, CRUD, REST-API (Komma-getrennt, optional)"></div>
      </div>
      <div class="c-foot">
        <button class="btn ghost sm" id="demo">✨ Beispiel einfügen</button>
        <span class="c-hint">Titel ≥ 3 · Beschreibung ≥ 10 Zeichen</span>
        <span class="sp"></span>
        <button class="btn" id="start">Workflow starten →</button>
      </div>
    </div>

    <div id="wfbar">
      <div class="wftop">
        <span class="state" id="wfstate">–</span>
        <span id="wftitle"></span>
        <span class="wfstat"><span class="mono" id="wfcount">0/0</span><span class="mono" id="wftime">00:00</span>
          <button class="btn ghost sm" id="stop" style="color:var(--fail);border-color:var(--fail);display:none">⛔ Stop</button></span>
      </div>
      <div class="bar"><i id="wffill"></i></div>
    </div>

    <div class="sechead" style="margin-top:26px"><h2>Agenten</h2><span class="n" id="acount"></span>
      <span class="sp"></span><span id="livehint"></span></div>
    <div class="grid" id="agents"></div>
  </section>

  <section class="sec" id="verlauf">
    <div class="sechead"><h2>Verlauf</h2><span class="n" id="hcount">0</span>
      <span class="sp"></span>
      <button class="btn ghost sm" id="hreload">↻ Aktualisieren</button>
      <button class="btn ghost sm" id="hclear">Zurücksetzen</button></div>
    <div id="history"></div>
  </section>
</main>
<div class="toast" id="toast"></div>

<script>
  const API_KEY="__APIKEY__", AGENTS=__AGENTS__, SYS=__SYSINFO__;
  const $=id=>document.getElementById(id);
  const esc=s=>(s==null?"":String(s)).replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
  const pad=n=>String(n).padStart(2,'0'), mmss=ms=>{const s=Math.max(0,Math.floor(ms/1000));return pad(Math.floor(s/60))+':'+pad(s%60);};
  const fmtDate=iso=>{ if(!iso)return'–'; try{return new Date(iso).toLocaleString('de-DE',{day:'2-digit',month:'2-digit',year:'2-digit',hour:'2-digit',minute:'2-digit'});}catch(e){return iso;} };
  const dur=(a,b)=>{ if(!a||!b)return''; const s=Math.round((new Date(b)-new Date(a))/1000); return s<60?s+'s':Math.floor(s/60)+'m '+(s%60)+'s'; };
  const H=async(u,o)=>fetch(u,Object.assign({headers:{"X-API-Key":API_KEY,"Content-Type":"application/json"}},o||{}));

  $("sys").innerHTML='<span class="pill">LLM <b>'+esc(SYS.llm_provider)+'</b></span>'+
    '<span class="pill">Embeddings <b>'+esc(SYS.embedding_provider)+'</b></span>'+
    '<span class="pill mono">'+esc(SYS.embedding_model)+' · '+SYS.vector_dimension+'d</span>';
  $("acount").textContent=AGENTS.length;

  const CLS={in_progress:'run',reviewing:'run',assigned:'wait',pending:'wait',completed:'ok',failed:'fail',blocked:'fail',cancelled:'fail'};
  const LABEL={run:'arbeitet',wait:'geplant',ok:'fertig',fail:'fehler',idle:'bereit'};
  const pickOut=t=>{ for(const v of Object.values(t.output_data||{})) if(typeof v==='string'&&v.length>20) return v;
    if(t.output_data&&t.output_data.error) return 'Fehler: '+t.output_data.error; return ''; };

  // ---- Agentenkarten ----
  $("agents").innerHTML=AGENTS.map(a=>
    '<div class="agent idle" id="ag-'+a.role+'">'+
      '<div class="ahead"><span class="ic">'+a.icon+'</span>'+
        '<div class="who"><span class="role">'+esc(a.role)+'</span>'+
        '<span class="model mono">'+esc(a.provider)+' · '+esc(a.model)+'</span></div>'+
        '<span class="badge"><span class="led"></span><span class="lab">bereit</span></span></div>'+
      '<div class="task"><span class="t">Wartet auf Aufgabe …</span></div>'+
      '<div class="caps">'+a.capabilities.slice(0,4).map(c=>'<span class="cap">'+esc(c)+'</span>').join('')+'</div>'+
      '<div class="foot"><span>t='+a.temperature+'</span><span class="timer"></span></div>'+
      '<div class="more">Ausgabe anzeigen ▾</div><div class="prev"></div></div>').join('');
  AGENTS.forEach(a=>{const el=$("ag-"+a.role);el.querySelector(".more").onclick=()=>{el.classList.toggle("show");
    el.querySelector(".more").textContent=el.classList.contains("show")?"Ausgabe ausblenden ▴":"Ausgabe anzeigen ▾";};});
  function setAgent(role,cls,title,out){const el=$("ag-"+role);if(!el)return;
    el.className='agent '+cls+(el.classList.contains('show')?' show':'')+(out?' hasout':'');
    el.querySelector(".badge .lab").textContent=LABEL[cls];
    el.querySelector(".task").innerHTML=title?esc(title):'<span class="t">Wartet auf Aufgabe …</span>';
    if(out)el.querySelector(".prev").textContent=out;}

  const started={},ended={};
  function tickTimers(){for(const a of AGENTS){const el=$("ag-"+a.role);if(!el)continue;const tm=el.querySelector(".timer");
    if(started[a.role]&&!ended[a.role])tm.textContent='⏱ '+mmss(Date.now()-started[a.role]);
    else if(started[a.role]&&ended[a.role])tm.textContent='⏱ '+mmss(ended[a.role]-started[a.role]);}}

  // ---- Workflow starten & live verfolgen ----
  let poll=null,timer=null,wfStart=0,cur="planning",curWid=null;
  const TERMINAL=new Set(["completed","failed","cancelled"]);
  function resetBtn(){$("start").disabled=false;$("start").textContent="Workflow starten →";$("stop").style.display="none";}
  async function stopWorkflow(){
    if(!curWid){return;}
    $("stop").disabled=true;$("stop").textContent="stoppt …";
    try{ await H("/api/v1/workflows/"+curWid+"/cancel",{method:"POST"}); toast("Workflow wird abgebrochen …"); }
    catch(e){ toast("Stop fehlgeschlagen: "+e); }
    $("stop").disabled=false;$("stop").textContent="⛔ Stop";
  }
  async function start(){
    const title=$("title").value.trim(),desc=$("desc").value.trim();
    if(title.length<3||desc.length<10){toast("Bitte Titel (≥3 Zeichen) und Beschreibung (≥10 Zeichen) angeben.");return;}
    $("start").disabled=true;$("start").textContent="startet …";
    Object.keys(started).forEach(k=>delete started[k]);Object.keys(ended).forEach(k=>delete ended[k]);
    AGENTS.forEach(a=>setAgent(a.role,'idle',null,''));
    try{
      const r=await H("/api/v1/workflows",{method:"POST",body:JSON.stringify({title,description:desc,
        context:$("ctx").value.trim(),requirements:$("reqs").value.split(",").map(s=>s.trim()).filter(Boolean)})});
      if(!r.ok){toast("Start fehlgeschlagen: HTTP "+r.status);resetBtn();return;}
      const wf=await r.json();$("wfbar").style.display="block";
      curWid=wf.workflow_id;$("stop").style.display="";
      $("livehint").className="live";$("livehint").textContent="● live";wfStart=Date.now();
      if(timer)clearInterval(timer);
      timer=setInterval(()=>{tickTimers();if(!TERMINAL.has(cur))$("wftime").textContent=mmss(Date.now()-wfStart);},500);
      watch(wf.workflow_id);
    }catch(e){toast("Netzwerkfehler: "+e);resetBtn();}
  }
  function watch(id){ if(poll)clearInterval(poll);
    const tick=async()=>{try{const r=await H("/api/v1/workflows/"+id);if(r.ok)renderLive(await r.json());}catch(e){}};
    tick();poll=setInterval(tick,1500);}
  function renderLive(wf){
    cur=wf.state;const ts=wf.tasks||[];const done=ts.filter(t=>["completed","failed"].includes(t.state)).length;
    $("wfstate").className="state "+(wf.state||"");$("wfstate").textContent=wf.state;
    $("wftitle").textContent=wf.title;$("wfcount").textContent=done+"/"+ts.length+" Tasks";
    $("wffill").style.width=ts.length?(100*done/ts.length)+"%":"0";
    const prio={run:4,wait:3,fail:2,ok:1},best={};
    for(const t of ts){const role=t.assigned_role;if(!role)continue;const c=CLS[t.state]||'idle';
      if(!best[role]||(prio[c]||0)>(prio[best[role].c]||0))best[role]={c,t};}
    for(const a of AGENTS){const b=best[a.role];if(!b){setAgent(a.role,'idle',null,'');continue;}
      const c=b.c;if(c==='run'&&!started[a.role])started[a.role]=Date.now();
      if((c==='ok'||c==='fail')&&!ended[a.role]){if(!started[a.role])started[a.role]=Date.now();ended[a.role]=Date.now();}
      setAgent(a.role,c,b.t.title,pickOut(b.t));}
    tickTimers();
    if(TERMINAL.has(wf.state)){clearInterval(poll);poll=null;if(timer)clearInterval(timer);
      $("wftime").textContent=mmss(Date.now()-wfStart);
      const ok=ts.filter(t=>t.state==='completed').length;
      $("livehint").className="";$("livehint").textContent=(wf.state==='completed'?"✓":"✗")+" "+ok+"/"+ts.length+" erfolgreich";
      resetBtn();toast("Workflow "+wf.state+" · "+ok+"/"+ts.length+" Tasks erfolgreich");loadHistory();}
  }

  // ---- Verlauf ----
  async function loadHistory(){
    try{const r=await H("/api/v1/workflows");if(!r.ok){return;}
      let list=await r.json();
      list.sort((a,b)=>new Date(b.created_at)-new Date(a.created_at));
      $("hcount").textContent=list.length;
      if(!list.length){$("history").innerHTML='<div class="empty"><span class="big">📋</span>Noch keine Workflows. Starte oben deinen ersten – er erscheint hier mit allen Details.</div>';return;}
      $("history").innerHTML=list.map(histCard).join('');
      document.querySelectorAll('.histhead').forEach(h=>h.onclick=()=>h.parentElement.classList.toggle('open'));
    }catch(e){}
  }
  function histCard(wf){
    const ts=wf.tasks||[];const ok=ts.filter(t=>t.state==='completed').length;
    const d=dur(wf.created_at,wf.completed_at);
    const files=ts.flatMap(t=>((t.output_data||{}).files)||[]);
    const gen=files.length
      ? '<div class="genbar"><b>📦 '+files.length+' Datei(en) erzeugt</b>'
        +'<button class="btn ghost sm" onclick="downloadZip(\''+wf.workflow_id+'\')">⬇ Projekt (ZIP)</button>'
        +'<div class="genlist">'+files.map(f=>'<code>'+esc(f)+'</code>').join('')+'</div></div>'
      : '';
    const body=ts.map(t=>{const out=pickOut(t);const ic=({__ICONS__})[t.assigned_role]||'•';
      const nf=((t.output_data||{}).files||[]).length;
      const badge=nf?'<span class="tag" style="background:var(--accent-soft);color:var(--accent)">📄 '+nf+'</span>':'';
      return '<div class="tk"><div class="tkhead"><span class="ic">'+ic+'</span><span class="r">'+esc(t.assigned_role||'-')+'</span>'+
        '<span class="tt">'+esc(t.title)+'</span>'+badge+'<span class="tag '+t.state+'" style="margin-left:auto">'+esc(t.state)+'</span></div>'+
        (out?'<pre>'+esc(out)+'</pre>':'<div class="noout">— keine Ausgabe —</div>')+'</div>';}).join('');
    return '<div class="hist"><div class="histhead"><span class="state '+wf.state+'">'+esc(wf.state)+'</span>'+
      '<span class="ttl">'+esc(wf.title)+'</span><span class="meta">'+
      (files.length?'<span>📦 '+files.length+'</span>':'')+'<span>'+ok+'/'+ts.length+' Tasks</span>'+(d?'<span>⏱ '+d+'</span>':'')+'<span>'+fmtDate(wf.created_at)+'</span>'+
      '<span class="chev">▸</span></span></div><div class="histbody">'+gen+(body||'<div class="empty">Keine Tasks</div>')+'</div></div>';
  }
  window.downloadZip=async(wid)=>{
    try{ const r=await H("/api/v1/workflows/"+wid+"/download");
      if(!r.ok){toast("Kein Download verfügbar (HTTP "+r.status+")");return;}
      const blob=await r.blob(); const url=URL.createObjectURL(blob);
      const a=document.createElement('a'); a.href=url; a.download='project_'+wid.slice(3,11)+'.zip'; a.click();
      setTimeout(()=>URL.revokeObjectURL(url),1000);
    }catch(e){toast("Download-Fehler: "+e);}
  };

  let tT=null; function toast(m){const t=$("toast");t.textContent=m;t.classList.add("show");if(tT)clearTimeout(tT);tT=setTimeout(()=>t.classList.remove("show"),4200);}

  $("start").onclick=start;
  $("stop").onclick=stopWorkflow;
  $("demo").onclick=()=>{$("title").value="Todo-App mit Authentifizierung";
    $("desc").value="Web-App: Nutzer registrieren/einloggen und verwalten persönliche Todo-Listen (CRUD). REST-API-Backend, einfaches Frontend, persistente Speicherung.";
    $("ctx").value="Kleines Team, Python/FastAPI + React, Docker.";$("reqs").value="Registrierung/Login, Todo CRUD, REST-API, Persistenz";};
  $("hreload").onclick=loadHistory;
  $("hclear").onclick=async()=>{ if(!confirm("Alles zurücksetzen? Löscht den kompletten Verlauf, das RAG-Wissen und alle Lektionen.")) return;
    const r=await H("/admin/reset",{method:"POST"}); toast(r.ok?"System zurückgesetzt.":"Reset fehlgeschlagen ("+r.status+")"); loadHistory(); };

  // Auto-Resume: läuft gerade ein Workflow (auch aus anderer Sitzung/Tab)?
  // Dann live dranhängen, damit die Agentenkarten sofort den Status zeigen.
  async function resumeRunning(){
    try{
      const r=await H("/api/v1/workflows"); if(!r.ok) return;
      const list=await r.json();
      const run=list.filter(w=>!TERMINAL.has(w.state))
                    .sort((a,b)=>new Date(b.created_at)-new Date(a.created_at))[0];
      if(!run) return;
      curWid=run.workflow_id; cur=run.state;
      $("wfbar").style.display="block"; $("stop").style.display="";
      $("livehint").className="live"; $("livehint").textContent="● live";
      wfStart=new Date(run.created_at).getTime();
      if(timer)clearInterval(timer);
      timer=setInterval(()=>{tickTimers();if(!TERMINAL.has(cur))$("wftime").textContent=mmss(Date.now()-wfStart);},500);
      watch(run.workflow_id);
    }catch(e){}
  }

  loadHistory();
  resumeRunning();
</script>
</body>
</html>"""


@router.get("/dashboard", response_class=HTMLResponse, tags=["Meta"],
            summary="Dashboard (Prompt + Live-Agenten + Verlauf)",
            description="Control-Panel: Prompt eingeben, live sehen was die Agenten tun, und den Verlauf mit vollen Details einsehen.")
async def dashboard() -> HTMLResponse:
    from app.config import settings

    html = (
        _HTML.replace("__AGENTS__", json.dumps(_agents_data(), ensure_ascii=False))
        .replace("__SYSINFO__", json.dumps(_system_info(), ensure_ascii=False))
        .replace("__ICONS__", ",".join(f'"{k}":"{v}"' for k, v in _ICONS.items()))
        .replace("__APIKEY__", settings.api_key)
    )
    return HTMLResponse(content=html)


_LESSONS_HTML = r"""<!doctype html>
<html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>ZAgentSystem · Lessons</title>
<style>
  :root{--bg:#f5f6f9;--panel:#fff;--fg:#0f172a;--muted:#64748b;--border:#e7e9ef;--soft:#f6f7fa;
    --fail:#dc2626;--fail-bg:#fee2e2;--ok:#059669;--ok-bg:#d1fae5;--accent:#6366f1}
  @media(prefers-color-scheme:dark){:root{--bg:#0a0c11;--panel:#141821;--fg:#e8eaf0;--muted:#8b95a5;--border:#242b38;
    --soft:#0f131b;--fail:#f87171;--fail-bg:#3a1d1d;--ok:#34d399;--ok-bg:#0f2e22;--accent:#818cf8}}
  *{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.55 system-ui,Segoe UI,Roboto,sans-serif}
  a{color:var(--accent);text-decoration:none}
  header{padding:14px 22px;border-bottom:1px solid var(--border);display:flex;gap:12px;align-items:center;flex-wrap:wrap;background:var(--panel)}
  h1{font-size:16px;margin:0;font-weight:800}.controls{display:flex;gap:8px;flex-wrap:wrap;margin-left:auto}
  select,button{font:inherit;color:var(--fg);background:var(--soft);border:1px solid var(--border);border-radius:9px;padding:7px 11px}
  button{background:var(--accent);color:#fff;border:none;cursor:pointer;font-weight:600}
  main{padding:22px;max-width:1180px;margin:0 auto}.meta{color:var(--muted);margin:0 0 14px}
  .grid{display:grid;gap:14px;grid-template-columns:repeat(auto-fill,minmax(320px,1fr))}
  .card{background:var(--panel);border:1px solid var(--border);border-radius:14px;padding:15px 16px;box-shadow:0 1px 2px rgba(15,23,42,.05)}
  .row{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:8px}
  .badge{font-size:11px;font-weight:700;padding:3px 9px;border-radius:999px;text-transform:uppercase;letter-spacing:.02em}
  .b-fail{color:var(--fail);background:var(--fail-bg)}.b-ok{color:var(--ok);background:var(--ok-bg)}
  .b-role{color:var(--accent);background:transparent;border:1px solid var(--border)}.count{margin-left:auto;color:var(--muted);font-size:12px}
  pre{white-space:pre-wrap;word-break:break-word;margin:0;font:13px/1.5 ui-monospace,Menlo,monospace}.empty{color:var(--muted);padding:40px;text-align:center}
</style></head><body>
<header><h1>🧠 Lessons</h1><div class="controls">
  <select id="role"><option value="">alle Rollen</option><option>orchestrator</option><option>requirements</option>
    <option>architect</option><option>frontend</option><option>backend</option><option>database</option>
    <option>devops</option><option>qa</option><option>security</option><option>documentation</option><option>github</option></select>
  <select id="outcome"><option value="">alle</option><option value="failure">Fehler</option><option value="success">Erfolge</option></select>
  <button id="load">Neu laden</button></div><a href="/dashboard">← Dashboard</a></header>
<main><p class="meta" id="meta">Lade …</p><div class="grid" id="grid"></div></main>
<script>
  const API_KEY="__APIKEY__",$=id=>document.getElementById(id),role=$("role"),outcome=$("outcome"),meta=$("meta"),grid=$("grid");
  const esc=s=>(s||"").replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
  async function load(){const p=new URLSearchParams();if(role.value)p.set("role",role.value);if(outcome.value)p.set("outcome",outcome.value);
    meta.textContent="Lade …";grid.innerHTML="";
    try{const r=await fetch("/api/v1/lessons?"+p,{headers:{"X-API-Key":API_KEY}});
      if(!r.ok){meta.textContent="Fehler: HTTP "+r.status;return;}const d=await r.json();render(d.lessons||[]);meta.textContent=(d.count||0)+" Lektion(en)";
    }catch(e){meta.textContent="Netzwerkfehler: "+e;}}
  function render(items){if(!items.length){grid.innerHTML='<div class="empty">Noch nichts gelernt – Lektionen entstehen bei Fehlern oder nach erfolgreichem Retry.</div>';return;}
    grid.innerHTML=items.map(it=>{const m=it.metadata||{},f=m.outcome==="failure";
      const b=f?'<span class="badge b-fail">Fehler</span>':'<span class="badge b-ok">Erfolg</span>';
      const rb=m.agent_role?'<span class="badge b-role">'+esc(m.agent_role)+'</span>':'';
      const oc=m.occurrences?'<span class="count">'+m.occurrences+'x</span>':(m.attempts?'<span class="count">'+m.attempts+' Versuch(e)</span>':'');
      return '<div class="card"><div class="row">'+b+rb+oc+'</div><pre>'+esc(it.content)+'</pre></div>';}).join("");}
  $("load").onclick=load;[role,outcome].forEach(el=>el.onchange=load);load();
</script></body></html>"""


@router.get("/dashboard/lessons", response_class=HTMLResponse, tags=["Meta"],
            summary="Lessons-Dashboard (HTML)", description="Gelernte Lektionen (lädt automatisch).")
async def lessons_dashboard() -> HTMLResponse:
    from app.config import settings

    return HTMLResponse(content=_LESSONS_HTML.replace("__APIKEY__", settings.api_key))
