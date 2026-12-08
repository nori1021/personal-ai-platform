from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import UtcDatetime
from app.services.settings_service import MODEL_NAME_PATTERN


class ApiKeyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    scopes: list[str] = Field(min_length=1, max_length=4)


class ApiKeyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    prefix: str
    scopes: list[str]
    created_at: UtcDatetime
    last_used_at: UtcDatetime | None
    revoked_at: UtcDatetime | None


class ApiKeyCreated(ApiKeyOut):
    key: str = Field(description="Shown only once. Store it securely; the server keeps only a hash.")


class WhoAmI(BaseModel):
    key_id: str
    name: str
    scopes: list[str]


class InferenceSettingsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    default_model: str | None = Field(default=None, pattern=MODEL_NAME_PATTERN)
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    context_window: int | None = Field(default=None, ge=256, le=32768)
    max_output_tokens: int | None = Field(default=None, ge=1, le=8192)
    max_concurrent_requests: int | None = Field(default=None, ge=1, le=4)
    request_timeout_seconds: int | None = Field(default=None, ge=10, le=900)
    default_system_prompt: str | None = Field(default=None, max_length=4000)


class ModelRequest(BaseModel):
    model: str = Field(pattern=MODEL_NAME_PATTERN)
