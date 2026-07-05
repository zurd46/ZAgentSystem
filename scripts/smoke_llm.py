"""Live-Smoke-Test für die LLM-Provider-Anbindung.

Baut das Chat-Modell (und optional Embeddings) für den aktiv konfigurierten
Provider und schickt einen minimalen echten Request. Dient dazu, vor einem
Workflow-Lauf zu prüfen, ob Provider/Key/URL/Modell tatsächlich funktionieren.

Nutzung:
    python scripts/smoke_llm.py                # aktiver Provider (LLM_PROVIDER)
    python scripts/smoke_llm.py --role backend # inkl. Per-Agent-Override
    python scripts/smoke_llm.py --embeddings   # zusätzlich Embeddings testen

Exit-Code 0 = Chat-Test ok, 1 = Chat-Test fehlgeschlagen.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

# Projektwurzel auf den Pfad legen, damit `app` importierbar ist,
# auch wenn das Skript aus scripts/ heraus gestartet wird.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from langchain_core.messages import HumanMessage  # noqa: E402

from app.config import settings  # noqa: E402
from app.llm import build_chat_model, build_embeddings, resolve_provider  # noqa: E402


async def _test_chat(role: str | None, provider: str | None) -> bool:
    role_provider = (settings.agent_overrides.get(role, {}) or {}).get("provider") if role else None
    cfg = resolve_provider(provider or role_provider)
    print(f"→ Chat  | provider={cfg.name} base_url={cfg.base_url or 'openai-default'} model={cfg.chat_model}")
    try:
        llm = build_chat_model(provider=provider, role=role)
        resp = await llm.ainvoke([HumanMessage(content="Antworte NUR mit dem Wort: OK")])
        text = (resp.content or "").strip()
        print(f"  ✓ Antwort erhalten: {text[:80]!r}")
        return True
    except Exception as exc:  # noqa: BLE001
        print(f"  ✗ FEHLER: {type(exc).__name__}: {exc}")
        return False


async def _test_embeddings() -> bool:
    print(f"→ Embed | provider={settings.embedding_provider or settings.llm_provider}")
    try:
        emb = build_embeddings()
        vec = await emb.aembed_query("Testsatz für Embeddings.")
        print(f"  ✓ Embedding erhalten: dim={len(vec)}")
        return True
    except Exception as exc:  # noqa: BLE001
        print(f"  ✗ FEHLER: {type(exc).__name__}: {exc}")
        return False


async def main() -> int:
    parser = argparse.ArgumentParser(description="LLM-Provider Smoke-Test")
    parser.add_argument("--role", default=None, help="Agenten-Rolle für Per-Agent-Override")
    parser.add_argument("--provider", default=None, help="Provider erzwingen (z.B. lmstudio)")
    parser.add_argument("--embeddings", action="store_true", help="Embeddings zusätzlich testen")
    args = parser.parse_args()

    print("═" * 60)
    print(f"Aktiver LLM_PROVIDER: {settings.llm_provider}"
          + (f"  (erzwungen: {args.provider})" if args.provider else ""))
    print("═" * 60)

    chat_ok = await _test_chat(args.role, args.provider)
    if args.embeddings:
        await _test_embeddings()

    print("═" * 60)
    print("Ergebnis:", "OK ✓" if chat_ok else "FEHLGESCHLAGEN ✗")
    return 0 if chat_ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
