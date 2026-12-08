from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import ModelName, UtcDatetime

MAX_MESSAGE_CHARS = 32_000


class ChatMessageIn(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)


class GenerationOverrides(BaseModel):
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    max_output_tokens: int | None = Field(default=None, ge=1, le=8192)
    context_window: int | None = Field(default=None, ge=256, le=32768)


class ChatCompletionRequest(BaseModel):
    model: ModelName | None = None
    messages: list[ChatMessageIn] = Field(min_length=1, max_length=200)
    stream: bool = False
    options: GenerationOverrides = Field(default_factory=GenerationOverrides)


class GenerateRequest(BaseModel):
    model: ModelName | None = None
    prompt: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)
    system: str | None = Field(default=None, max_length=4000)
    stream: bool = False
    options: GenerationOverrides = Field(default_factory=GenerationOverrides)


class InferenceMetrics(BaseModel):
    model: str
    provider: str
    is_mock: bool
    time_to_first_token_ms: float | None = None
    total_time_ms: float | None = None
    load_duration_ms: float | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    tokens_per_second: float | None = None
    gpu_offload_percent: float | None = None
    processor: str | None = None


class CompletionResponse(BaseModel):
    request_id: str
    model: str
    content: str
    status: Literal["completed", "cancelled"]
    is_mock: bool
    metrics: InferenceMetrics


class ConversationCreate(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    model: ModelName | None = None
    system_prompt: str | None = Field(default=None, max_length=4000)


class ConversationUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    model: ModelName | None = None
    system_prompt: str | None = Field(default=None, max_length=4000)


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    role: str
    content: str
    status: str
    model: str | None
    metrics: dict | None
    is_mock: bool
    created_at: UtcDatetime


class ConversationSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    model: str | None
    system_prompt: str | None
    created_at: UtcDatetime
    updated_at: UtcDatetime
    message_count: int = 0


class ConversationDetail(ConversationSummary):
    messages: list[MessageOut]


class SendMessageRequest(BaseModel):
    content: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)
    model: ModelName | None = None
    options: GenerationOverrides = Field(default_factory=GenerationOverrides)


class RegenerateRequest(BaseModel):
    model: ModelName | None = None
    options: GenerationOverrides = Field(default_factory=GenerationOverrides)
