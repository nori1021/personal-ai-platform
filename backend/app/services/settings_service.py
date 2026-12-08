from datetime import UTC, datetime
from threading import Lock

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, sessionmaker

from app.database.models import AppSetting
from app.providers.base import GenerationOptions

MODEL_NAME_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._\-/:]{0,127}$"
INFERENCE_SETTINGS_KEY = "inference"


class InferenceSettings(BaseModel):
    default_model: str = Field(default="qwen2.5:1.5b", pattern=MODEL_NAME_PATTERN)
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    context_window: int = Field(default=2048, ge=256, le=32768)
    max_output_tokens: int = Field(default=512, ge=1, le=8192)
    max_concurrent_requests: int = Field(default=1, ge=1, le=4)
    request_timeout_seconds: int = Field(default=120, ge=10, le=900)
    default_system_prompt: str = Field(default="", max_length=4000)

    def generation_options(self, **overrides: float | int | None) -> GenerationOptions:
        values = {
            "temperature": self.temperature,
            "context_window": self.context_window,
            "max_output_tokens": self.max_output_tokens,
            "timeout_seconds": float(self.request_timeout_seconds),
        }
        values.update({k: v for k, v in overrides.items() if v is not None})
        return GenerationOptions(**values)


class SettingsService:
    """Caches user-editable settings in memory; the database is the source of truth across restarts."""

    def __init__(self, session_factory: sessionmaker[Session]):
        self._session_factory = session_factory
        self._lock = Lock()
        self._inference = self._load()

    def _load(self) -> InferenceSettings:
        with self._session_factory() as db:
            row = db.get(AppSetting, INFERENCE_SETTINGS_KEY)
            if row is None or not isinstance(row.value, dict):
                return InferenceSettings()
            # Unknown or invalid stored values fall back to defaults field by field.
            merged = InferenceSettings().model_dump()
            for key, value in row.value.items():
                if key in merged:
                    try:
                        InferenceSettings(**{**merged, key: value})
                        merged[key] = value
                    except ValueError:
                        continue
            return InferenceSettings(**merged)

    @property
    def inference(self) -> InferenceSettings:
        return self._inference

    def update_inference(self, changes: dict) -> InferenceSettings:
        with self._lock:
            updated = InferenceSettings(**{**self._inference.model_dump(), **changes})
            with self._session_factory() as db:
                row = db.get(AppSetting, INFERENCE_SETTINGS_KEY)
                if row is None:
                    row = AppSetting(key=INFERENCE_SETTINGS_KEY, value={})
                    db.add(row)
                row.value = updated.model_dump()
                row.updated_at = datetime.now(UTC)
                db.commit()
            self._inference = updated
            return updated
