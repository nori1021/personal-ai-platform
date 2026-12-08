from pathlib import Path

from sqlalchemy import select

from app.database.models import ApiKey, AuditLog
from tests.conftest import auth, issue_key


def test_health_is_public_and_minimal(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["mock_mode"] is True
    assert "system" not in body
    assert response.headers["content-type"] == "application/json; charset=utf-8"


def test_missing_and_invalid_keys_are_rejected(client):
    assert client.get("/api/v1/system/status").json()["error"]["code"] == "UNAUTHORIZED"
    response = client.get("/api/v1/system/status", headers=auth("pap_" + "x" * 43))
    assert response.status_code == 401
    response = client.get("/api/v1/system/status", headers={"X-API-Key": "not-a-key"})
    assert response.status_code == 401


def test_x_api_key_header_is_accepted(client):
    key = issue_key(client, ["read"])
    assert client.get("/api/v1/auth/me", headers={"X-API-Key": key}).status_code == 200


def test_scopes_are_enforced(client):
    read_key = issue_key(client, ["read"])
    response = client.post(
        "/api/v1/chat", headers=auth(read_key), json={"messages": [{"role": "user", "content": "hi"}]}
    )
    assert response.status_code == 403
    assert client.put("/api/v1/settings", headers=auth(read_key), json={"temperature": 0.5}).status_code == 403
    assert client.get("/api/v1/api-keys", headers=auth(read_key)).status_code == 403


def test_key_lifecycle_and_revocation(client, admin_headers):
    created = client.post("/api/v1/api-keys", headers=admin_headers, json={"name": "app", "scopes": ["chat"]})
    assert created.status_code == 201
    raw = created.json()["key"]
    assert raw.startswith("pap_")
    assert client.get("/api/v1/auth/me", headers=auth(raw)).json()["scopes"] == ["chat"]

    listing = client.get("/api/v1/api-keys", headers=admin_headers).json()
    assert all("key" not in item and "key_hash" not in item for item in listing)

    key_id = created.json()["id"]
    assert client.post(f"/api/v1/api-keys/{key_id}/revoke", headers=admin_headers).status_code == 200
    assert client.get("/api/v1/auth/me", headers=auth(raw)).status_code == 401


def test_unknown_scope_rejected(client, admin_headers):
    response = client.post("/api/v1/api-keys", headers=admin_headers, json={"name": "x", "scopes": ["root"]})
    assert response.status_code == 422


def test_api_keys_are_not_stored_in_plaintext(client, settings):
    raw = issue_key(client, ["admin"])
    container = client.app.state.container
    with container.db.session() as db:
        row = db.scalar(select(ApiKey))
        assert row.key_hash != raw and raw not in row.key_hash
    db_file = Path(settings.database_url.removeprefix("sqlite:///"))
    for path in db_file.parent.glob("test.db*"):
        assert raw.encode() not in path.read_bytes()


def test_failed_auth_is_audited_without_secret(client):
    bad = "pap_" + "y" * 43
    client.get("/api/v1/system/status", headers=auth(bad))
    with client.app.state.container.db.session() as db:
        log = db.scalar(select(AuditLog).where(AuditLog.event == "auth.failed"))
        assert log is not None
        assert bad not in str(log.detail)


def test_rate_limit(make_client):
    client = make_client(rate_limit_per_minute=3)
    key = issue_key(client, ["read"])
    codes = [client.get("/api/v1/auth/me", headers=auth(key)).status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]


def test_cors_only_allows_configured_origins(client):
    allowed = client.options("/api/v1/health", headers={
        "Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"})
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:5173"
    denied = client.options("/api/v1/health", headers={
        "Origin": "http://evil.example", "Access-Control-Request-Method": "GET"})
    assert "access-control-allow-origin" not in denied.headers
