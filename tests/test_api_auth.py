"""Tests für API-Key-Authentifizierung."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.config import settings

client = TestClient(app)


def test_health_without_key() -> None:
    """Gesundheitscheck OHNE API-Key sollte 401 geben."""
    response = client.get("/api/v1/health")
    assert response.status_code == 401
    assert "API-Key fehlt" in response.text


def test_health_with_wrong_key() -> None:
    """Gesundheitscheck mit falschem Key -> 403."""
    response = client.get("/api/v1/health", headers={"X-API-Key": "wrong-key"})
    assert response.status_code == 403


def test_health_with_valid_key() -> None:
    """Gesundheitscheck mit gültigem Key -> 200."""
    response = client.get("/api/v1/health", headers={"X-API-Key": settings.api_key})
    assert response.status_code == 200
    data = response.json()
    assert "status" in data


def test_root_unprotected() -> None:
    """Root-Endpunkt ist ungeschützt."""
    response = client.get("/")
    assert response.status_code == 200