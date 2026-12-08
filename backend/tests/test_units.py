from types import SimpleNamespace

from sqlalchemy import create_engine, inspect

from app.core.logging import redact
from app.database.migrate import upgrade_to_head
from app.security.rate_limit import SlidingWindowRateLimiter
from app.services.chat import build_history, make_title
from app.services.system_monitor import parse_cuda_version, parse_gpu_csv
from tests.conftest import auth


def test_parse_gpu_csv():
    status = parse_gpu_csv("NVIDIA GeForce GTX 1650 Ti, 621.24, 31, 4096, 483, 3613, 42, 6.12, 55.00\n")
    assert status.available and status.name == "NVIDIA GeForce GTX 1650 Ti"
    assert status.memory_total_mb == 4096 and status.memory_used_mb == 483
    assert status.temperature_c == 42 and status.power_draw_w == 6.12


def test_parse_gpu_csv_handles_unavailable_fields():
    status = parse_gpu_csv("GPU, 500.1, [N/A], 4096, 100, 3996, [N/A], [Not Supported], N/A")
    assert status.utilization_percent is None and status.temperature_c is None
    assert status.power_draw_w is None and status.power_limit_w is None


def test_parse_gpu_csv_rejects_garbage():
    assert parse_gpu_csv("garbage").available is False


def test_parse_cuda_version_both_formats():
    assert parse_cuda_version("| NVIDIA-SMI 551.86   Driver Version: 551.86   CUDA Version: 12.4 |") == "12.4"
    assert parse_cuda_version("| NVIDIA-SMI 621.24  KMD Version: 621.24  CUDA UMD Version: 13.5 |") == "13.5"
    assert parse_cuda_version("no cuda here") is None


def test_rate_limiter_window():
    limiter = SlidingWindowRateLimiter(2, window_seconds=10)
    assert limiter.check("a", now=0)[0] and limiter.check("a", now=1)[0]
    allowed, retry = limiter.check("a", now=2)
    assert not allowed and retry == 8
    assert limiter.check("a", now=10.5)[0]
    assert limiter.check("b", now=2)[0]


def test_redaction():
    text = "key=pap_abcdefghijklmnopqrstuvwxyz012345 Authorization: Bearer secret123 password=hunter2"
    redacted = redact(text)
    assert "abcdefghijklmnop" not in redacted and "secret123" not in redacted and "hunter2" not in redacted


def test_build_history_keeps_newest_messages_within_budget():
    messages = [SimpleNamespace(role="user" if i % 2 == 0 else "assistant", content=f"{i}" * 400,
                                status="completed") for i in range(20)]
    history = build_history("sys", messages, context_window=1024, max_output_tokens=512)
    assert history[0].role == "system"
    assert history[-1].content == messages[-1].content
    assert len(history) < 21


def test_build_history_skips_failed_messages():
    messages = [SimpleNamespace(role="user", content="q", status="completed"),
                SimpleNamespace(role="assistant", content="", status="error")]
    assert [m.role for m in build_history(None, messages, 2048, 512)] == ["user"]


def test_make_title():
    assert make_title("  hello   world ") == "hello world"
    assert len(make_title("x" * 500)) == 60
    assert make_title("") == "New chat"


def test_migrations_create_schema(tmp_path):
    url = f"sqlite:///{(tmp_path / 'migrate.db').as_posix()}"
    upgrade_to_head(url)
    tables = set(inspect(create_engine(url)).get_table_names())
    assert {"api_keys", "conversations", "messages", "settings", "inference_runs",
            "request_logs", "audit_logs"} <= tables


def test_settings_persist_and_validate(make_client, admin_headers, client):
    response = client.put("/api/v1/settings", headers=admin_headers, json={"temperature": 0.7})
    assert response.json()["temperature"] == 0.7
    assert client.put("/api/v1/settings", headers=admin_headers, json={"temperature": 5}).status_code == 422
    assert client.put("/api/v1/settings", headers=admin_headers, json={"unknown": 1}).status_code == 422
    restarted = make_client()
    assert restarted.get("/api/v1/settings", headers=admin_headers).json()["temperature"] == 0.7


def test_model_management_with_mock(client, admin_headers):
    models = client.get("/api/v1/models", headers=admin_headers).json()
    assert models["is_mock"] is True
    assert {c["name"] for c in models["catalog"]} >= {"qwen2.5:1.5b", "llama3.2:3b"}

    assert client.post("/api/v1/models/load", headers=admin_headers, json={"model": "mock:echo"}).status_code == 200
    assert client.get("/api/v1/models", headers=admin_headers).json()["installed"][0]["loaded"] is True
    assert client.post("/api/v1/models/unload", headers=admin_headers, json={"model": "mock:echo"}).status_code == 200

    assert client.put("/api/v1/models/active", headers=admin_headers,
                      json={"model": "not-installed:1b"}).status_code == 422
    assert client.post("/api/v1/models/pull", headers=admin_headers, json={"model": "bad name!"}).status_code == 422


def test_deleting_a_loaded_model_unloads_it_first(client, admin_headers):
    assert client.post("/api/v1/models/load", headers=admin_headers, json={"model": "mock:echo"}).status_code == 200
    assert client.delete("/api/v1/models/mock:echo", headers=admin_headers).status_code == 200
    models = client.get("/api/v1/models", headers=admin_headers).json()
    assert models["installed"] == []
    assert models["running"] == []


def test_system_status_reports_real_or_null_values(client, admin_headers):
    status = client.get("/api/v1/system/status", headers=auth(admin_headers["Authorization"][7:])).json()
    system = status["system"]
    assert system["ram_total_mb"] and system["ram_total_mb"] > 0
    gpu = system["gpu"]
    assert gpu["available"] in (True, False)
    if not gpu["available"]:
        assert gpu["error"] and gpu["memory_used_mb"] is None
    assert status["server"]["mock_mode"] is True
