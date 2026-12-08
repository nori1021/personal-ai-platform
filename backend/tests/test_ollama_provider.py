import asyncio
import json

import httpx
import pytest

from app.providers.base import (
    ChatMessage,
    GenerationOptions,
    ProviderInsufficientMemory,
    ProviderModelNotFound,
)
from app.providers.ollama import OllamaProvider


def provider_with(handler) -> OllamaProvider:
    client = httpx.AsyncClient(base_url="http://ollama.test", transport=httpx.MockTransport(handler))
    return OllamaProvider("http://ollama.test", client=client)


def ndjson(*items: dict) -> bytes:
    return "\n".join(json.dumps(i) for i in items).encode() + b"\n"


def test_stream_parses_tokens_and_stats():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content)
        return httpx.Response(200, content=ndjson(
            {"message": {"role": "assistant", "content": "Hel"}, "done": False},
            {"message": {"role": "assistant", "content": "lo"}, "done": False},
            {"message": {"role": "assistant", "content": ""}, "done": True, "prompt_eval_count": 12,
             "eval_count": 40, "eval_duration": 2_000_000_000, "total_duration": 3_000_000_000},
        ))

    provider = provider_with(handler)

    async def run():
        return [c async for c in provider.stream("qwen2.5:1.5b", [ChatMessage("user", "hi")],
                                                 GenerationOptions(temperature=0.2, context_window=2048,
                                                                   max_output_tokens=512))]

    chunks = asyncio.run(run())
    assert "".join(c.content for c in chunks) == "Hello"
    stats = chunks[-1].stats
    assert stats.input_tokens == 12 and stats.output_tokens == 40
    assert stats.tokens_per_second == 20.0
    assert stats.total_duration_ms == 3000.0
    assert captured["body"]["options"] == {"temperature": 0.2, "num_ctx": 2048, "num_predict": 512}


@pytest.mark.parametrize(("status", "error", "expected"), [
    (404, "model 'x' not found", ProviderModelNotFound),
    (500, "model requires more system memory (5.1 GiB) than is available (3.2 GiB)", ProviderInsufficientMemory),
])
def test_errors_are_classified(status, error, expected):
    provider = provider_with(lambda request: httpx.Response(status, json={"error": error}))

    async def run():
        return [c async for c in provider.stream("x", [ChatMessage("user", "hi")], GenerationOptions())]

    with pytest.raises(expected):
        asyncio.run(run())


def test_in_stream_error_is_raised():
    provider = provider_with(lambda request: httpx.Response(200, content=ndjson({"error": "CUDA out of memory"})))

    async def run():
        return [c async for c in provider.stream("x", [ChatMessage("user", "hi")], GenerationOptions())]

    with pytest.raises(ProviderInsufficientMemory):
        asyncio.run(run())


def test_list_running_reports_gpu_offload():
    payload = {"models": [{"name": "qwen3:4b", "size": 3_232_917_092, "size_vram": 2_340_327_259}]}
    provider = provider_with(lambda request: httpx.Response(200, json=payload))
    running = asyncio.run(provider.list_running())
    assert running[0].gpu_offload_percent == 72.4


def test_health_check_reports_unreachable_server():
    def handler(request):
        raise httpx.ConnectError("refused", request=request)

    health = asyncio.run(provider_with(handler).health_check())
    assert health.ok is False and "Cannot connect" in health.error


def test_generate_uses_generate_endpoint():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/generate"
        body = json.loads(request.content)
        assert body["system"] == "be brief" and body["stream"] is False
        return httpx.Response(200, json={"response": "ok", "done": True, "eval_count": 1,
                                         "eval_duration": 1_000_000})

    result = asyncio.run(provider_with(handler).generate("m", "hi", GenerationOptions(), system="be brief"))
    assert result.content == "ok" and result.is_mock is False
