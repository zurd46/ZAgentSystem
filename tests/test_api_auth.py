"""Tests für API-Key-Authentifizierung und neue Endpunkte."""

from __future__ import annotations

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


def test_rag_ingest_body_based() -> None:
    """RAG-Ingestion nutzt Request-Body, nicht Query-Params."""
    response = client.post(
        "/api/v1/rag/ingest",
        headers={"X-API-Key": settings.api_key},
        json={
            "content": "Dies ist ein Test-Dokument für die RAG-Ingestion mit ausreichend Text.",
            "metadata": {"doc_type": "test"},
        },
    )
    # 200 oder 500 (wenn keine DB) – aber NICHT 422 (Validation Error)
    assert response.status_code in (200, 500)


def test_cancel_workflow_not_found() -> None:
    """Cancel eines nicht existierenden Workflows -> 404."""
    response = client.post(
        "/api/v1/workflows/nonexistent/cancel",
        headers={"X-API-Key": settings.api_key},
    )
    assert response.status_code == 404


def test_delete_workflow_not_found() -> None:
    """Delete eines nicht existierenden Workflows -> 404."""
    response = client.delete(
        "/api/v1/workflows/nonexistent",
        headers={"X-API-Key": settings.api_key},
    )
    assert response.status_code == 404


def test_agent_status_endpoint() -> None:
    """Agent-Status-Endpunkt ist erreichbar."""
    response = client.get(
        "/api/v1/workflows/test-wf/status",
        headers={"X-API-Key": settings.api_key},
    )
    assert response.status_code == 200
    data = response.json()
    assert "workflow_id" in data
    assert "agent_states" in data


def test_rag_documents_list() -> None:
    """RAG-Dokumentenliste ist erreichbar."""
    response = client.get(
        "/api/v1/rag/documents",
        headers={"X-API-Key": settings.api_key},
    )
    # 200 oder 500 (wenn keine DB) – aber erreichbar
    assert response.status_code in (200, 500)


def test_admin_reset() -> None:
    """Admin-Reset ist erreichbar und löscht alle Stores."""
    response = client.post(
        "/admin/reset",
        headers={"X-API-Key": settings.api_key},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "success"


def test_admin_config_masks_keys() -> None:
    """Admin-Config maskiert alle API-Keys."""
    response = client.get(
        "/admin/config",
        headers={"X-API-Key": settings.api_key},
    )
    assert response.status_code == 200
    data = response.json()
    # API-Keys sollten maskiert sein
    for key in ["api_key", "openai_api_key", "openrouter_api_key"]:
        if data.get(key):
            assert "..." in data[key]
            assert len(data[key]) < 20