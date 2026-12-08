import asyncio
import contextlib
import logging
import time
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime

import psutil
from sqlalchemy.orm import Session, sessionmaker

from app.core.errors import (
    AppError,
    InsufficientMemory,
    LLMError,
    LLMTimeout,
    LLMUnavailable,
    ModelNotFound,
    ServerBusy,
)
from app.database.models import InferenceRun, new_id
from app.providers.base import (
    ChatMessage,
    GenerationOptions,
    GenerationStats,
    LLMProvider,
    ProviderError,
    ProviderInsufficientMemory,
    ProviderModelNotFound,
    ProviderTimeout,
    ProviderUnavailable,
    RunningModel,
)

logger = logging.getLogger("pap.inference")


def map_provider_error(exc: ProviderError) -> AppError:
    if isinstance(exc, ProviderUnavailable):
        return LLMUnavailable(
            f"{exc}. Make sure Ollama is running (e.g. start the Ollama app or run `ollama serve`)."
        )
    if isinstance(exc, ProviderTimeout):
        return LLMTimeout(str(exc))
    if isinstance(exc, ProviderModelNotFound):
        return ModelNotFound(f"{exc}. Download it from Model Manager first.")
    if isinstance(exc, ProviderInsufficientMemory):
        return InsufficientMemory(
            f"Not enough memory to run the model: {exc}. Try a smaller model or a smaller context window."
        )
    return LLMError(str(exc) or "LLM runtime error")


def check_free_memory(min_free_ram_mb: int) -> None:
    available_mb = psutil.virtual_memory().available / (1024 * 1024)
    if available_mb < min_free_ram_mb:
        raise InsufficientMemory(
            f"Only {available_mb:.0f} MB of RAM is available (minimum {min_free_ram_mb} MB). "
            "Close other applications or unload models before running inference."
        )


def describe_processor(gpu_offload_percent: float | None) -> str | None:
    if gpu_offload_percent is None:
        return None
    if gpu_offload_percent >= 99.5:
        return "GPU"
    if gpu_offload_percent <= 0.5:
        return "CPU"
    return f"GPU+CPU ({gpu_offload_percent:.0f}% on GPU)"


def find_running(running: list[RunningModel], model: str) -> RunningModel | None:
    candidates = {model, f"{model}:latest"}
    return next((item for item in running if item.name in candidates), None)


@dataclass
class ActiveRequest:
    id: str
    model: str
    source: str
    started_at: datetime
    cancel_event: asyncio.Event = field(default_factory=asyncio.Event)


class InferenceManager:
    """Limits concurrent inference (default 1 for a 4GB GPU) and tracks cancellable requests."""

    def __init__(self, get_limit: Callable[[], int]):
        self._get_limit = get_limit
        self._cond = asyncio.Condition()
        self._active: dict[str, ActiveRequest] = {}
        self._waiting = 0

    @property
    def active(self) -> list[ActiveRequest]:
        return list(self._active.values())

    @property
    def waiting(self) -> int:
        return self._waiting

    def cancel(self, request_id: str) -> bool:
        active = self._active.get(request_id)
        if active is None:
            return False
        active.cancel_event.set()
        return True

    @contextlib.asynccontextmanager
    async def slot(self, *, model: str, source: str, wait_timeout: float,
                   request_id: str | None = None) -> AsyncIterator[ActiveRequest]:
        request = ActiveRequest(
            id=request_id or new_id(), model=model, source=source, started_at=datetime.now(UTC)
        )
        self._waiting += 1
        try:
            async with self._cond:
                try:
                    await asyncio.wait_for(
                        self._cond.wait_for(lambda: len(self._active) < max(1, self._get_limit())),
                        timeout=wait_timeout,
                    )
                except TimeoutError as exc:
                    raise ServerBusy(
                        "Another inference request is still running. Try again shortly."
                    ) from exc
                self._active[request.id] = request
        finally:
            self._waiting -= 1
        try:
            yield request
        finally:
            async with self._cond:
                self._active.pop(request.id, None)
                self._cond.notify_all()


@dataclass
class StreamEvent:
    type: str  # start | token | done | cancelled | error
    data: dict


class InferenceEngine:
    """Runs a streamed chat completion with cancellation, timeout, metrics and run logging."""

    def __init__(self, provider: LLMProvider, manager: InferenceManager,
                 session_factory: sessionmaker[Session], min_free_ram_mb: int):
        self.provider = provider
        self.manager = manager
        self.session_factory = session_factory
        self.min_free_ram_mb = min_free_ram_mb

    def preflight(self) -> None:
        check_free_memory(self.min_free_ram_mb)

    async def stream(self, *, model: str, messages: list[ChatMessage], options: GenerationOptions,
                     source: str, api_key_id: str | None = None,
                     request_id: str | None = None) -> AsyncIterator[StreamEvent]:
        run = InferenceRun(
            id=new_id(), source=source, model=model, provider=self.provider.name, status="running",
            api_key_id=api_key_id,
        )
        try:
            self.preflight()
            async with self.manager.slot(
                model=model, source=source, wait_timeout=options.timeout_seconds, request_id=request_id
            ) as active:
                yield StreamEvent("start", {
                    "request_id": active.id, "model": model, "provider": self.provider.name,
                    "is_mock": self.provider.is_mock,
                })
                async for event in self._run(active, run, model, messages, options):
                    yield event
        except AppError as exc:
            run.status, run.error_code = "failed", exc.code
            yield StreamEvent("error", exc.to_dict())
        finally:
            if run.status == "running":
                # Generator closed early, e.g. the HTTP client disconnected.
                run.status = "cancelled"
            self._save_run(run)

    async def _run(self, active: ActiveRequest, run: InferenceRun, model: str,
                   messages: list[ChatMessage], options: GenerationOptions) -> AsyncIterator[StreamEvent]:
        started = time.perf_counter()
        first_token_at: float | None = None
        parts: list[str] = []
        stats = GenerationStats()
        iterator = aiter(self.provider.stream(model, messages, options))
        cancel_wait = asyncio.ensure_future(active.cancel_event.wait())
        pending_chunk: asyncio.Future | None = None
        outcome = "completed"
        deadline = started + options.timeout_seconds

        def metrics() -> dict:
            total_ms = round((time.perf_counter() - started) * 1000, 1)
            ttft_ms = round((first_token_at - started) * 1000, 1) if first_token_at else None
            run.time_to_first_token_ms, run.total_time_ms = ttft_ms, total_ms
            run.input_tokens, run.output_tokens = stats.input_tokens, stats.output_tokens
            run.tokens_per_second = stats.tokens_per_second
            return {
                "model": model,
                "provider": self.provider.name,
                "is_mock": self.provider.is_mock,
                "time_to_first_token_ms": ttft_ms,
                "total_time_ms": total_ms,
                "load_duration_ms": stats.load_duration_ms,
                "input_tokens": stats.input_tokens,
                "output_tokens": stats.output_tokens,
                "tokens_per_second": stats.tokens_per_second,
                "gpu_offload_percent": run.gpu_offload_percent,
                "processor": describe_processor(run.gpu_offload_percent),
            }

        try:
            while True:
                remaining = deadline - time.perf_counter()
                if remaining <= 0:
                    raise LLMTimeout(f"Generation exceeded {options.timeout_seconds:.0f}s timeout")
                pending_chunk = asyncio.ensure_future(anext(iterator))
                done, _ = await asyncio.wait(
                    {pending_chunk, cancel_wait}, timeout=remaining, return_when=asyncio.FIRST_COMPLETED
                )
                if cancel_wait in done:
                    outcome = "cancelled"
                    break
                if pending_chunk not in done:
                    raise LLMTimeout(f"Generation exceeded {options.timeout_seconds:.0f}s timeout")
                try:
                    chunk = pending_chunk.result()
                except StopAsyncIteration:
                    break
                finally:
                    pending_chunk = None
                if chunk.content:
                    if first_token_at is None:
                        first_token_at = time.perf_counter()
                    parts.append(chunk.content)
                    yield StreamEvent("token", {"content": chunk.content})
                if chunk.done:
                    stats = chunk.stats or stats
                    break
        except ProviderError as exc:
            run.status = "failed"
            error = map_provider_error(exc)
            run.error_code = error.code
            yield StreamEvent("error", {**error.to_dict(), "content": "".join(parts), "metrics": metrics()})
            return
        except LLMTimeout as exc:
            run.status, run.error_code = "timeout", exc.code
            yield StreamEvent("error", {**exc.to_dict(), "content": "".join(parts), "metrics": metrics()})
            return
        finally:
            cancel_wait.cancel()
            if pending_chunk is not None:
                pending_chunk.cancel()
                with contextlib.suppress(BaseException):
                    await pending_chunk
            with contextlib.suppress(Exception):
                await iterator.aclose()

        if outcome == "completed":
            run.gpu_offload_percent = await self._gpu_offload(model)
        run.status = outcome
        yield StreamEvent(outcome, {"content": "".join(parts), "metrics": metrics()})

    async def _gpu_offload(self, model: str) -> float | None:
        try:
            running = find_running(await self.provider.list_running(), model)
        except ProviderError:
            return None
        return running.gpu_offload_percent if running else None

    def _save_run(self, run: InferenceRun) -> None:
        try:
            with self.session_factory() as db:
                db.merge(run)
                db.commit()
        except Exception:  # noqa: BLE001 - metrics logging must never break a response
            logger.exception("Failed to persist inference run")
