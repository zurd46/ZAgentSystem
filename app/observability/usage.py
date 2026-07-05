"""Token- und Kostenerfassung für LLM-Aufrufe.

Ein Multi-Agent-System auf bezahlten Providern *muss* seinen Verbrauch messen –
sonst gibt es keine Kostenkontrolle und keine Budget-Guardrails. Der Tracker
aggregiert Tokens pro Provider/Modell und pro Agenten-Rolle und schätzt die
Kosten anhand einer konfigurierbaren Preistabelle (USD pro 1M Tokens).

Prozessweiter Singleton, threadsicher. Aggregiert – keine Roh-Prompts (Privacy).
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Any

from loguru import logger

# Preis-Schätzung in USD pro 1 Mio. Tokens (input, output). Nur grobe Richtwerte
# für gängige Modelle; unbekannte Modelle werden mit 0.0 geführt (Tokens zählen
# trotzdem). Über settings.model_prices (JSON) erweiter-/überschreibbar.
_DEFAULT_PRICES: dict[str, tuple[float, float]] = {
    "gpt-4o": (2.50, 10.00),
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4-turbo": (10.00, 30.00),
    "gpt-4": (30.00, 60.00),
    "openai/gpt-4o": (2.50, 10.00),
    "openai/gpt-4o-mini": (0.15, 0.60),
    "anthropic/claude-3.5-sonnet": (3.00, 15.00),
    "meta-llama/llama-3.3-70b-instruct-turbo": (0.88, 0.88),
}


@dataclass
class UsageRecord:
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    cost_usd: float = 0.0

    def add(self, in_tok: int, out_tok: int, cost: float) -> None:
        self.calls += 1
        self.input_tokens += in_tok
        self.output_tokens += out_tok
        self.total_tokens += in_tok + out_tok
        self.cost_usd += cost

    def as_dict(self) -> dict[str, Any]:
        return {
            "calls": self.calls,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "total_tokens": self.total_tokens,
            "cost_usd": round(self.cost_usd, 6),
        }


@dataclass
class _State:
    total: UsageRecord = field(default_factory=UsageRecord)
    by_model: dict[str, UsageRecord] = field(default_factory=dict)
    by_role: dict[str, UsageRecord] = field(default_factory=dict)
    by_workflow: dict[str, UsageRecord] = field(default_factory=dict)


class UsageTracker:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._s = _State()
        self._prices = dict(_DEFAULT_PRICES)
        self._load_price_overrides()

    def _load_price_overrides(self) -> None:
        from app.config import settings

        overrides = getattr(settings, "model_prices", None) or {}
        for model, price in overrides.items():
            try:
                self._prices[str(model).lower()] = (float(price[0]), float(price[1]))
            except (TypeError, ValueError, IndexError):
                logger.warning(f"Ungültiger Preis-Override für '{model}' – ignoriert")

    def _estimate_cost(self, model: str, in_tok: int, out_tok: int) -> float:
        price = self._prices.get((model or "").lower())
        if not price:
            return 0.0
        return (in_tok / 1_000_000) * price[0] + (out_tok / 1_000_000) * price[1]

    def record(
        self,
        *,
        model: str,
        role: str | None,
        input_tokens: int,
        output_tokens: int,
        workflow_id: str | None = None,
    ) -> None:
        cost = self._estimate_cost(model, input_tokens, output_tokens)
        with self._lock:
            self._s.total.add(input_tokens, output_tokens, cost)
            self._s.by_model.setdefault(model or "?", UsageRecord()).add(
                input_tokens, output_tokens, cost
            )
            if role:
                self._s.by_role.setdefault(role, UsageRecord()).add(
                    input_tokens, output_tokens, cost
                )
            if workflow_id:
                self._s.by_workflow.setdefault(workflow_id, UsageRecord()).add(
                    input_tokens, output_tokens, cost
                )

    def workflow_tokens(self, workflow_id: str) -> int:
        with self._lock:
            rec = self._s.by_workflow.get(workflow_id)
            return rec.total_tokens if rec else 0

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "total": self._s.total.as_dict(),
                "by_model": {k: v.as_dict() for k, v in self._s.by_model.items()},
                "by_role": {k: v.as_dict() for k, v in self._s.by_role.items()},
            }

    def reset(self) -> None:
        with self._lock:
            self._s = _State()


_tracker: UsageTracker | None = None


def get_usage_tracker() -> UsageTracker:
    global _tracker
    if _tracker is None:
        _tracker = UsageTracker()
    return _tracker


def extract_usage(response: Any) -> tuple[int, int]:
    """Input-/Output-Tokens aus einer LangChain-Antwort ziehen (best-effort).

    LangChain 1.x hängt ``usage_metadata`` (input_tokens/output_tokens) an die
    ``AIMessage``. Ältere/andere Provider liefern es in ``response_metadata``.
    """
    usage = getattr(response, "usage_metadata", None)
    if isinstance(usage, dict):
        return int(usage.get("input_tokens", 0) or 0), int(
            usage.get("output_tokens", 0) or 0
        )

    meta = getattr(response, "response_metadata", None) or {}
    token_usage = meta.get("token_usage") or meta.get("usage") or {}
    if token_usage:
        return int(token_usage.get("prompt_tokens", 0) or 0), int(
            token_usage.get("completion_tokens", 0) or 0
        )
    return 0, 0
