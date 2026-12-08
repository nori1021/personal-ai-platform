from types import SimpleNamespace

import psutil

from app.providers.mock import MOCK_PREFIX
from app.providers.ollama import OllamaProvider
from tests.conftest import auth, issue_key, parse_sse

CHAT_BODY = {"messages": [{"role": "user", "content": "hello"}]}


def test_chat_completion_is_clearly_marked_as_mock(client):
    key = issue_key(client, ["chat"])
    response = client.post("/api/v1/chat", headers=auth(key), json=CHAT_BODY)
    assert response.status_code == 200
    body = response.json()
    assert body["is_mock"] is True
    assert body["content"].startswith(MOCK_PREFIX)
    assert body["metrics"]["provider"] == "mock"
    assert body["status"] == "completed"


def test_chat_streaming_event_sequence(client):
    key = issue_key(client, ["chat"])
    response = client.post("/api/v1/chat", headers=auth(key), json={**CHAT_BODY, "stream": True})
    assert response.headers["content-type"].startswith("text/event-stream")
    events = parse_sse(response.text)
    types = [t for t, _ in events]
    assert types[0] == "start" and types[-1] == "completed"
    assert "token" in types
    streamed = "".join(d["content"] for t, d in events if t == "token")
    assert streamed == events[-1][1]["content"]


def test_generate_endpoint(client):
    key = issue_key(client, ["chat"])
    response = client.post("/api/v1/generate", headers=auth(key), json={"prompt": "ping"})
    assert response.status_code == 200
    assert "ping" in response.json()["content"]


def test_unknown_model_returns_404(client):
    key = issue_key(client, ["chat"])
    response = client.post("/api/v1/chat", headers=auth(key), json={**CHAT_BODY, "model": "nope:1b"})
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "MODEL_NOT_FOUND"


def test_invalid_model_name_is_rejected(client):
    key = issue_key(client, ["chat"])
    response = client.post("/api/v1/chat", headers=auth(key), json={**CHAT_BODY, "model": "../../etc"})
    assert response.status_code == 422


def test_ollama_down_returns_503(make_client):
    client = make_client(provider=OllamaProvider("http://127.0.0.1:9"))
    key = issue_key(client, ["admin"])
    response = client.post("/api/v1/chat", headers=auth(key), json=CHAT_BODY)
    assert response.status_code == 503
    error = response.json()["error"]
    assert error["code"] == "LLM_UNAVAILABLE"
    assert "Ollama" in error["message"]

    assert client.get("/api/v1/models", headers=auth(key)).status_code == 503
    status = client.get("/api/v1/system/status", headers=auth(key)).json()
    assert status["ollama"]["connected"] is False
    assert client.get("/api/v1/health").json()["llm_connected"] is False


def test_low_memory_is_refused_before_inference(make_client, monkeypatch):
    client = make_client(min_free_ram_mb=10_000_000)
    key = issue_key(client, ["chat"])
    monkeypatch.setattr(psutil, "virtual_memory", lambda: SimpleNamespace(available=100 * 1024 * 1024))
    response = client.post("/api/v1/chat", headers=auth(key), json=CHAT_BODY)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "INSUFFICIENT_MEMORY"


def test_request_body_validation(client):
    key = issue_key(client, ["chat"])
    assert client.post("/api/v1/chat", headers=auth(key), json={"messages": []}).status_code == 422
    too_long = {"messages": [{"role": "user", "content": "x" * 40_000}]}
    assert client.post("/api/v1/chat", headers=auth(key), json=too_long).status_code == 422


def test_inference_runs_are_logged(client, admin_headers):
    client.post("/api/v1/chat", headers=admin_headers, json=CHAT_BODY)
    logs = client.get("/api/v1/logs?kind=inference", headers=admin_headers).json()
    assert logs[0]["status"] == "completed"
    requests = client.get("/api/v1/logs?kind=requests", headers=admin_headers).json()
    assert any(r["path"] == "/api/v1/chat" for r in requests)
    assert all("authorization" not in str(r).lower() for r in requests)
