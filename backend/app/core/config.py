from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent
DATA_DIR = REPO_ROOT / "data"
CONFIG_DIR = REPO_ROOT / "config"


class Settings(BaseSettings):
    """Process-level settings loaded from environment variables / `.env`.

    User-editable inference settings live in the database (see services/settings_service.py).
    """

    model_config = SettingsConfigDict(
        env_prefix="PAP_",
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Personal AI Platform"

    database_url: str = f"sqlite:///{(DATA_DIR / 'database' / 'pap.db').as_posix()}"
    log_dir: Path = DATA_DIR / "logs"
    frontend_dist: Path = REPO_ROOT / "frontend" / "dist"
    model_catalog_path: Path = CONFIG_DIR / "models.catalog.json"

    llm_provider: str = "ollama"
    ollama_base_url: str = "http://127.0.0.1:11434"

    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )
    rate_limit_per_minute: int = 120
    min_free_ram_mb: int = 300
    max_request_body_bytes: int = 1_000_000
    metrics_interval_seconds: float = 5.0
    metrics_history_size: int = 720
    nvidia_smi_timeout_seconds: float = 5.0

    @field_validator("llm_provider")
    @classmethod
    def _validate_provider(cls, value: str) -> str:
        value = value.strip().lower()
        if value not in {"ollama", "mock"}:
            raise ValueError("PAP_LLM_PROVIDER must be 'ollama' or 'mock'")
        return value

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
