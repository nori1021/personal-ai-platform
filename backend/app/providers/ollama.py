import json
import logging
from collections.abc import AsyncIterator

import httpx

from app.providers.base import (
    ChatMessage,
    GenerationOptions,
    GenerationResult,
    GenerationStats,
    HealthStatus,
    LLMProvider,
    ModelInfo,
    ProviderError,
    ProviderInsufficientMemory,
    ProviderModelNotFound,
    ProviderTimeout,
    ProviderUnavailable,
    PullProgress,
    RunningModel,
    StreamChunk,
)

logger = logging.getLogger("pap.providers.ollama")

_MEMORY_ERROR_MARKERS = ("memory", "out of memory", "oom", "cudamalloc", "insufficient")


def _ns_to_ms(value: object) -> float | None:
    if isinstance(value, int | float) and value > 0:
        return round(value / 1_000_000, 2)
    return None


def parse_stats(payload: dict) -> GenerationStats:
    eval_count = payload.get("eval_count")
    eval_duration = payload.get("eval_duration")
    tps = None
    if isinstance(eval_count, int) and isinstance(eval_duration, int) and eval_duration > 0:
        tps = round(eval_count / (eval_duration / 1_000_000_000), 2)
    return GenerationStats(
        input_tokens=payload.get("prompt_eval_count"),
        output_tokens=eval_count,
        total_duration_ms=_ns_to_ms(payload.get("total_duration")),
        load_duration_ms=_ns_to_ms(payload.get("load_duration")),
        eval_duration_ms=_ns_to_ms(eval_duration),
        tokens_per_second=tps,
    )


def classify_error(status_code: int | None, message: str, model: str | None = None) -> ProviderError:
    lowered = message.lower()
    if any(marker in lowered for marker in _MEMORY_ERROR_MARKERS):
        return ProviderInsufficientMemory(message)
    if status_code == 404 or ("not found" in lowered and "model" in lowered):
        return ProviderModelNotFound(message or f"Model '{model}' not found")
    return ProviderError(message or f"Ollama returned HTTP {status_code}")


def _to_model_info(item: dict) -> ModelInfo:
    details = item.get("details") or {}
    return ModelInfo(
        name=item.get("name") or item.get("model", ""),
        size_bytes=item.get("size"),
        family=details.get("family"),
        parameter_size=details.get("parameter_size"),
        quantization=details.get("quantization_level"),
        modified_at=item.get("modified_at"),
        details={
            "format": details.get("format"),
            "context_length": details.get("context_length"),
            "capabilities": item.get("capabilities"),
        },
    )


class OllamaProvider(LLMProvider):
    name = "ollama"
    is_mock = False

    def __init__(self, base_url: str, client: httpx.AsyncClient | None = None):
        self.base_url = base_url.rstrip("/")
        self._client = client or httpx.AsyncClient(
            base_url=self.base_url, timeout=httpx.Timeout(30.0, connect=3.0)
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    @staticmethod
    def _options(options: GenerationOptions) -> dict:
        return {
            "temperature": options.temperature,
            "num_ctx": options.context_window,
            "num_predict": options.max_output_tokens,
        }

    async def _request(self, method: str, path: str, *, json_body: dict | None = None,
                       timeout: float | None = None, model: str | None = None) -> httpx.Response:
        try:
            response = await self._client.request(
                method, path, json=json_body,
                timeout=httpx.Timeout(timeout, connect=3.0) if timeout else httpx.USE_CLIENT_DEFAULT,
            )
        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
            raise ProviderUnavailable(f"Cannot connect to Ollama at {self.base_url}") from exc
        except httpx.TimeoutException as exc:
            raise ProviderTimeout("Ollama request timed out") from exc
        except httpx.HTTPError as exc:
            raise ProviderUnavailable(f"Ollama request failed: {exc.__class__.__name__}") from exc
        if response.status_code >= 400:
            raise classify_error(response.status_code, self._error_text(response), model)
        return response

    @staticmethod
    def _error_text(response: httpx.Response) -> str:
        try:
            return str(response.json().get("error", response.text))
        except (ValueError, AttributeError):
            return response.text

    async def health_check(self) -> HealthStatus:
        try:
            response = await self._request("GET", "/api/version", timeout=3.0)
            return HealthStatus(ok=True, provider=self.name, version=response.json().get("version"))
        except ProviderError as exc:
            return HealthStatus(ok=False, provider=self.name, error=str(exc))

    async def list_models(self) -> list[ModelInfo]:
        response = await self._request("GET", "/api/tags")
        return [_to_model_info(item) for item in response.json().get("models", [])]

    async def get_model_info(self, model: str) -> ModelInfo:
        for info in await self.list_models():
            if info.name == model:
                return info
        raise ProviderModelNotFound(f"Model '{model}' is not installed")

    async def list_running(self) -> list[RunningModel]:
        response = await self._request("GET", "/api/ps", timeout=5.0)
        return [
            RunningModel(
                name=item.get("name") or item.get("model", ""),
                size_bytes=item.get("size"),
                size_vram_bytes=item.get("size_vram"),
                expires_at=item.get("expires_at"),
            )
            for item in response.json().get("models", [])
        ]

    async def generate(self, model: str, prompt: str, options: GenerationOptions,
                       system: str | None = None) -> GenerationResult:
        body = {"model": model, "prompt": prompt, "stream": False, "options": self._options(options)}
        if system:
            body["system"] = system
        response = await self._request(
            "POST", "/api/generate", json_body=body, timeout=options.timeout_seconds, model=model
        )
        payload = response.json()
        return GenerationResult(
            content=payload.get("response", ""), model=model, is_mock=False, stats=parse_stats(payload)
        )

    async def chat(self, model: str, messages: list[ChatMessage],
                   options: GenerationOptions) -> GenerationResult:
        body = {
            "model": model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": False,
            "options": self._options(options),
        }
        response = await self._request(
            "POST", "/api/chat", json_body=body, timeout=options.timeout_seconds, model=model
        )
        payload = response.json()
        return GenerationResult(
            content=(payload.get("message") or {}).get("content", ""),
            model=model,
            is_mock=False,
            stats=parse_stats(payload),
        )

    async def stream(self, model: str, messages: list[ChatMessage],
                     options: GenerationOptions) -> AsyncIterator[StreamChunk]:
        body = {
            "model": model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": True,
            "options": self._options(options),
        }
        # Per-read timeout: generous because the first token can wait on model loading.
        timeout = httpx.Timeout(options.timeout_seconds, connect=3.0)
        try:
            async with self._client.stream("POST", "/api/chat", json=body, timeout=timeout) as response:
                if response.status_code >= 400:
                    await response.aread()
                    raise classify_error(response.status_code, self._error_text(response), model)
                async for line in response.aiter_lines():
                    if not line.strip():
                        continue
                    try:
                        payload = json.loads(line)
                    except json.JSONDecodeError:
                        logger.warning("Skipping malformed stream line from Ollama")
                        continue
                    if "error" in payload:
                        raise classify_error(None, str(payload["error"]), model)
                    content = (payload.get("message") or {}).get("content", "")
                    if payload.get("done"):
                        yield StreamChunk(content=content, done=True, stats=parse_stats(payload))
                        return
                    if content:
                        yield StreamChunk(content=content)
        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
            raise ProviderUnavailable(f"Cannot connect to Ollama at {self.base_url}") from exc
        except httpx.TimeoutException as exc:
            raise ProviderTimeout("Ollama did not respond within the request timeout") from exc
        except httpx.HTTPError as exc:
            raise ProviderUnavailable(f"Ollama stream failed: {exc.__class__.__name__}") from exc

    async def pull_model(self, model: str) -> AsyncIterator[PullProgress]:
        timeout = httpx.Timeout(None, connect=3.0)
        try:
            async with self._client.stream(
                "POST", "/api/pull", json={"model": model, "stream": True}, timeout=timeout
            ) as response:
                if response.status_code >= 400:
                    await response.aread()
                    raise classify_error(response.status_code, self._error_text(response), model)
                async for line in response.aiter_lines():
                    if not line.strip():
                        continue
                    payload = json.loads(line)
                    if "error" in payload:
                        raise classify_error(None, str(payload["error"]), model)
                    yield PullProgress(
                        status=str(payload.get("status", "")),
                        total=payload.get("total"),
                        completed=payload.get("completed"),
                    )
        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
            raise ProviderUnavailable(f"Cannot connect to Ollama at {self.base_url}") from exc
        except httpx.HTTPError as exc:
            raise ProviderUnavailable(f"Model download failed: {exc.__class__.__name__}") from exc

    async def delete_model(self, model: str) -> None:
        await self._request("DELETE", "/api/delete", json_body={"model": model}, model=model)

    async def load_model(self, model: str, options: GenerationOptions) -> None:
        body = {
            "model": model,
            "prompt": "",
            "stream": False,
            "options": {"num_ctx": options.context_window},
        }
        await self._request(
            "POST", "/api/generate", json_body=body, timeout=options.timeout_seconds, model=model
        )

    async def unload_model(self, model: str) -> None:
        await self._request(
            "POST", "/api/generate",
            json_body={"model": model, "prompt": "", "stream": False, "keep_alive": 0},
            model=model,
        )
