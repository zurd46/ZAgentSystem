"""Tests für die Produktions-Härtung: Sicherheits-Gate, Secret-Masking,
Admin-Trennung, Rate-Limiting, Usage-Tracking, Liveness."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import DEFAULT_API_KEY, Settings, settings
from app.main import app

client = TestClient(app)
AUTH = {settings.api_key_header: settings.api_key}


# ── Produktions-Sicherheitscheck (Fail-fast) ──────────────────────────────


def test_production_rejects_default_api_key() -> None:
    with pytest.raises(ValueError):
        Settings(
            environment="production",
            api_key=DEFAULT_API_KEY,
            admin_api_key="admin-strong",
            cors_origins="https://app.example.com",
        )


def test_production_rejects_wildcard_cors() -> None:
    with pytest.raises(ValueError):
        Settings(
            environment="production",
            api_key="strong-key-123",
            admin_api_key="admin-strong-456",
            cors_origins="*",
        )


def test_production_rejects_shared_admin_key() -> None:
    with pytest.raises(ValueError):
        Settings(
            environment="production",
            api_key="same-key-123",
            admin_api_key="same-key-123",
            cors_origins="https://app.example.com",
        )


def test_production_accepts_clean_config() -> None:
    s = Settings(
        environment="production",
        api_key="strong-key-123",
        admin_api_key="admin-strong-456",
        cors_origins="https://app.example.com,https://admin.example.com",
    )
    assert s.is_production
    assert s.effective_admin_api_key != s.api_key
    assert s.cors_origins_list == [
        "https://app.example.com",
        "https://admin.example.com",
    ]


# ── Secret-Masking in /admin/config ───────────────────────────────────────


def test_admin_config_masks_all_secrets() -> None:
    resp = client.get("/admin/config", headers=AUTH)
    assert resp.status_code == 200
    cfg = resp.json()
    for name, value in cfg.items():
        lname = name.lower()
        if any(m in lname for m in ("key", "secret", "token")) and isinstance(value, str) and value:
            assert "…" in value, f"Secret-Feld '{name}' wurde nicht maskiert"
    # DB-URL mit Credentials wird ohne Passwort ausgeliefert.
    db_url = cfg.get("database_url", "")
    assert "zagent:zagent@" not in db_url


def test_admin_requires_key() -> None:
    assert client.get("/admin/config").status_code == 401
    assert client.get("/admin/config", headers={settings.api_key_header: "falsch"}).status_code == 403


# ── Rate-Limiting ─────────────────────────────────────────────────────────


def test_rate_limit_triggers_429(monkeypatch) -> None:
    from app.api.rate_limit import reset

    monkeypatch.setattr(settings, "rate_limit_requests", 3)
    reset()
    codes = [client.get("/api/v1/health", headers=AUTH).status_code for _ in range(5)]
    reset()
    assert 429 in codes
    assert codes.count(200) == 3


# ── Usage-Tracking ────────────────────────────────────────────────────────


def test_usage_endpoint_and_tracker() -> None:
    from app.observability.usage import UsageTracker

    tracker = UsageTracker()
    tracker.record(
        model="gpt-4o-mini",
        role="backend",
        input_tokens=1000,
        output_tokens=500,
        workflow_id="wf-test",
    )
    snap = tracker.snapshot()
    assert snap["total"]["total_tokens"] == 1500
    assert snap["total"]["cost_usd"] == pytest.approx(0.00045, rel=1e-3)
    assert tracker.workflow_tokens("wf-test") == 1500

    assert client.get("/api/v1/usage", headers=AUTH).status_code == 200


# ── Liveness (ungeschützt) ────────────────────────────────────────────────


def test_livez_is_public() -> None:
    resp = client.get("/livez")
    assert resp.status_code == 200
    assert resp.json()["status"] == "alive"
