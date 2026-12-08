from app.providers.mock import MOCK_PREFIX
from tests.conftest import parse_sse


def _send(client, headers, conversation_id, text):
    response = client.post(f"/api/v1/conversations/{conversation_id}/messages", headers=headers,
                           json={"content": text})
    assert response.status_code == 200
    return parse_sse(response.text)


def test_conversation_flow(client, admin_headers):
    created = client.post("/api/v1/conversations", headers=admin_headers, json={})
    assert created.status_code == 201
    conversation_id = created.json()["id"]

    events = _send(client, admin_headers, conversation_id, "こんにちは")
    assert [t for t, _ in events][0] == "user_message"
    assert events[-1][0] == "completed"

    detail = client.get(f"/api/v1/conversations/{conversation_id}", headers=admin_headers).json()
    assert detail["title"] == "こんにちは"
    assert [m["role"] for m in detail["messages"]] == ["user", "assistant"]
    assistant = detail["messages"][1]
    assert assistant["is_mock"] is True and assistant["content"].startswith(MOCK_PREFIX)
    assert assistant["metrics"]["model"] == "mock:echo"

    renamed = client.patch(f"/api/v1/conversations/{conversation_id}", headers=admin_headers,
                           json={"title": "Renamed"})
    assert renamed.json()["title"] == "Renamed"

    listing = client.get("/api/v1/conversations", headers=admin_headers).json()
    assert listing[0]["id"] == conversation_id and listing[0]["message_count"] == 2

    markdown = client.get(f"/api/v1/conversations/{conversation_id}/export", headers=admin_headers)
    assert "# Renamed" in markdown.text and "[MOCK]" in markdown.text
    exported = client.get(f"/api/v1/conversations/{conversation_id}/export?format=json",
                          headers=admin_headers).json()
    assert len(exported["messages"]) == 2

    assert client.delete(f"/api/v1/conversations/{conversation_id}", headers=admin_headers).status_code == 200
    assert client.get(f"/api/v1/conversations/{conversation_id}", headers=admin_headers).status_code == 404


def test_regenerate_replaces_last_reply(client, admin_headers):
    conversation_id = client.post("/api/v1/conversations", headers=admin_headers, json={}).json()["id"]
    _send(client, admin_headers, conversation_id, "first")
    response = client.post(f"/api/v1/conversations/{conversation_id}/regenerate", headers=admin_headers, json={})
    assert parse_sse(response.text)[-1][0] == "completed"
    messages = client.get(f"/api/v1/conversations/{conversation_id}", headers=admin_headers).json()["messages"]
    assert [m["role"] for m in messages] == ["user", "assistant"]


def test_history_survives_restart(make_client, admin_headers, client):
    conversation_id = client.post("/api/v1/conversations", headers=admin_headers, json={}).json()["id"]
    _send(client, admin_headers, conversation_id, "persist me")

    restarted = make_client()  # new app instance on the same SQLite file
    detail = restarted.get(f"/api/v1/conversations/{conversation_id}", headers=admin_headers).json()
    assert detail["messages"][0]["content"] == "persist me"
    assert len(detail["messages"]) == 2


def test_errors_are_saved_on_the_assistant_message(client, admin_headers):
    conversation_id = client.post("/api/v1/conversations", headers=admin_headers,
                                  json={"model": "missing:1b"}).json()["id"]
    events = _send(client, admin_headers, conversation_id, "hi")
    assert events[-1][0] == "error" and events[-1][1]["code"] == "MODEL_NOT_FOUND"
    messages = client.get(f"/api/v1/conversations/{conversation_id}", headers=admin_headers).json()["messages"]
    assert messages[-1]["status"] == "error"
    assert messages[-1]["metrics"]["error"]["code"] == "MODEL_NOT_FOUND"
