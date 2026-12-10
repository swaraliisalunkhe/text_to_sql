"""Backend API tests for the unified Text-to-SQL service."""

from fastapi.testclient import TestClient
import os

from web_api.main import app

client = TestClient(app)


def test_health_endpoint():
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["api_available"] is True
    assert data["retrieval_available"] is True


def test_database_schema_endpoint():
    resp = client.get("/api/database/schema")
    assert resp.status_code == 200
    data = resp.json()
    assert data["database_name"] == "lending_sample"
    assert data["table_count"] == 7
    assert data["column_count"] == 86
    findings = data["data_quality_findings"]
    assert len(findings) == 2
    assert findings[0]["column"] == "outlet_code" and findings[0]["null_count"] == 27
    assert findings[1]["column"] == "manager_id" and findings[1]["null_count"] == 1


def test_database_relationships_and_rules():
    rel_resp = client.get("/api/database/relationships")
    assert rel_resp.status_code == 200
    assert rel_resp.json()["relationship_count"] == 15

    rules_resp = client.get("/api/database/rules")
    assert rules_resp.status_code == 200
    assert rules_resp.json()["rule_count"] == 15


def test_retrieve_endpoint():
    resp = client.post(
        "/api/retrieve",
        json={"question": "How many group loans were paid out in June 2026?"},
    )
    assert resp.status_code == 200
    ctx = resp.json()["result"]
    assert ctx["debug"]["mode"] == "scored_retrieval"
    assert any(t["name"] == "group_loans" for t in ctx["tables"])


def test_evaluation_endpoints():
    r1 = client.get("/api/evaluation/retrieval")
    assert r1.status_code == 200
    assert r1.json()["results"]["question_counts"]["total"] == 46

    r2 = client.get("/api/evaluation/sql-generation")
    assert r2.status_code == 200
    assert r2.json()["runs"]["final"]["summary"]["questions"] == 10

    r3 = client.get("/api/evaluation/testing")
    assert r3.status_code == 200
    assert r3.json()["available"] is True


def test_query_missing_config_returns_503(monkeypatch):
    for key in ("GEMINI_API_KEY", "DB_HOST", "DB_PORT", "DB_NAME", "DB_USER", "DB_PASSWORD"):
        monkeypatch.delenv(key, raising=False)
    resp = client.post("/api/query", json={"question": "How many loans?"})
    assert resp.status_code == 503
    assert resp.json()["detail"]["error"] == "missing_configuration"
