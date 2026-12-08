import asyncio
import json
import logging
import re
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from app.core.errors import AppError, ValidationFailed
from app.providers.base import GenerationOptions, LLMProvider, ProviderError
from app.services.inference import map_provider_error
from app.services.settings_service import MODEL_NAME_PATTERN

logger = logging.getLogger("pap.models")
_MODEL_NAME_RE = re.compile(MODEL_NAME_PATTERN)


def validate_model_name(name: str) -> str:
    name = name.strip()
    if not _MODEL_NAME_RE.match(name) or ".." in name:
        raise ValidationFailed(f"Invalid model name: {name!r}")
    return name


def load_catalog(path: Path) -> list[dict]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return [m for m in data.get("models", []) if isinstance(m, dict) and m.get("name")]
    except (OSError, ValueError):
        logger.warning("Model catalog not readable: %s", path)
        return []


@dataclass
class PullState:
    model: str
    status: str
    total: int | None = None
    completed: int | None = None
    error: str | None = None
    done: bool = False
    started_at: str = ""
    finished_at: str | None = None

    @property
    def percent(self) -> float | None:
        if self.total and self.completed is not None:
            return round(self.completed / self.total * 100, 1)
        return None

    def to_dict(self) -> dict:
        return {**asdict(self), "percent": self.percent}


class ModelManager:
    """Downloads run as background tasks so progress survives page reloads."""

    def __init__(self, provider: LLMProvider, catalog_path: Path):
        self.provider = provider
        self.catalog_path = catalog_path
        self._pulls: dict[str, PullState] = {}
        self._tasks: dict[str, asyncio.Task] = {}

    def catalog(self) -> list[dict]:
        return load_catalog(self.catalog_path)

    def pulls(self) -> list[dict]:
        return [state.to_dict() for state in self._pulls.values()]

    def start_pull(self, model: str) -> PullState:
        model = validate_model_name(model)
        task = self._tasks.get(model)
        if task is not None and not task.done():
            return self._pulls[model]
        state = PullState(model=model, status="starting", started_at=datetime.now(UTC).isoformat())
        self._pulls[model] = state
        self._tasks[model] = asyncio.create_task(self._run_pull(state))
        return state

    def cancel_pull(self, model: str) -> bool:
        task = self._tasks.get(model)
        if task is None or task.done():
            return False
        task.cancel()
        return True

    async def _run_pull(self, state: PullState) -> None:
        try:
            async for progress in self.provider.pull_model(state.model):
                state.status = progress.status
                if progress.total is not None:
                    state.total = progress.total
                    state.completed = progress.completed or 0
            if state.status != "success":
                state.status, state.error = "failed", "Download ended without a success status"
        except asyncio.CancelledError:
            state.status, state.error = "cancelled", "Download cancelled"
        except ProviderError as exc:
            state.status, state.error = "failed", map_provider_error(exc).message
        except Exception as exc:  # noqa: BLE001 - surface unexpected failures to the UI
            logger.exception("Model pull failed")
            state.status, state.error = "failed", str(exc)
        finally:
            state.done = True
            state.finished_at = datetime.now(UTC).isoformat()

    async def _call(self, coro):  # noqa: ANN001, ANN202
        try:
            return await coro
        except ProviderError as exc:
            raise map_provider_error(exc) from exc

    async def delete(self, model: str) -> None:
        model = validate_model_name(model)
        # Ollama keeps a deleted model in VRAM until its keep_alive expires.
        if any(r.name == model for r in await self.running()):
            await self.unload(model)
        await self._call(self.provider.delete_model(model))

    async def load(self, model: str, options: GenerationOptions) -> None:
        await self._call(self.provider.load_model(validate_model_name(model), options))

    async def unload(self, model: str) -> None:
        await self._call(self.provider.unload_model(validate_model_name(model)))

    async def installed(self) -> list:
        return await self._call(self.provider.list_models())

    async def running(self) -> list:
        return await self._call(self.provider.list_running())

    async def installed_or_none(self) -> tuple[list | None, AppError | None]:
        try:
            return await self.installed(), None
        except AppError as exc:
            return None, exc
