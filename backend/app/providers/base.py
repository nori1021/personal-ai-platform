from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Literal

Role = Literal["system", "user", "assistant"]


@dataclass(frozen=True)
class ChatMessage:
    role: Role
    content: str


@dataclass(frozen=True)
class GenerationOptions:
    temperature: float = 0.2
    context_window: int = 2048
    max_output_tokens: int = 512
    timeout_seconds: float = 120


@dataclass
class GenerationStats:
    """Metrics reported by the runtime. Fields stay None when the runtime does not report them."""

    input_tokens: int | None = None
    output_tokens: int | None = None
    total_duration_ms: float | None = None
    load_duration_ms: float | None = None
    eval_duration_ms: float | None = None
    tokens_per_second: float | None = None


@dataclass
class StreamChunk:
    content: str = ""
    done: bool = False
    stats: GenerationStats | None = None


@dataclass
class GenerationResult:
    content: str
    model: str
    is_mock: bool
    stats: GenerationStats = field(default_factory=GenerationStats)


@dataclass
class ModelInfo:
    name: str
    size_bytes: int | None = None
    family: str | None = None
    parameter_size: str | None = None
    quantization: str | None = None
    modified_at: str | None = None
    details: dict = field(default_factory=dict)


@dataclass
class RunningModel:
    name: str
    size_bytes: int | None = None
    size_vram_bytes: int | None = None
    expires_at: str | None = None

    @property
    def gpu_offload_percent(self) -> float | None:
        if not self.size_bytes or self.size_vram_bytes is None:
            return None
        return round(min(self.size_vram_bytes / self.size_bytes, 1.0) * 100, 1)


@dataclass
class HealthStatus:
    ok: bool
    provider: str
    version: str | None = None
    error: str | None = None


@dataclass
class PullProgress:
    status: str
    total: int | None = None
    completed: int | None = None


class ProviderError(Exception):
    """Base error raised by providers. Subclasses map to API error codes."""


class ProviderUnavailable(ProviderError):
    pass


class ProviderTimeout(ProviderError):
    pass


class ProviderModelNotFound(ProviderError):
    pass


class ProviderInsufficientMemory(ProviderError):
    pass


class LLMProvider(ABC):
    """Runtime-agnostic interface. Services depend on this, never on a concrete runtime."""

    name: str = "base"
    is_mock: bool = False

    @abstractmethod
    async def generate(
        self, model: str, prompt: str, options: GenerationOptions, system: str | None = None
    ) -> GenerationResult: ...

    @abstractmethod
    async def chat(
        self, model: str, messages: list[ChatMessage], options: GenerationOptions
    ) -> GenerationResult: ...

    @abstractmethod
    def stream(
        self, model: str, messages: list[ChatMessage], options: GenerationOptions
    ) -> AsyncIterator[StreamChunk]: ...

    @abstractmethod
    async def list_models(self) -> list[ModelInfo]: ...

    @abstractmethod
    async def get_model_info(self, model: str) -> ModelInfo: ...

    @abstractmethod
    async def health_check(self) -> HealthStatus: ...

    # Model lifecycle management. Runtimes without these capabilities raise ProviderError.

    @abstractmethod
    async def list_running(self) -> list[RunningModel]: ...

    @abstractmethod
    def pull_model(self, model: str) -> AsyncIterator[PullProgress]: ...

    @abstractmethod
    async def delete_model(self, model: str) -> None: ...

    @abstractmethod
    async def load_model(self, model: str, options: GenerationOptions) -> None: ...

    @abstractmethod
    async def unload_model(self, model: str) -> None: ...

    async def aclose(self) -> None:
        return None
