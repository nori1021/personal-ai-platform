import time
from dataclasses import dataclass, field

from app.core.config import Settings
from app.database.session import Database
from app.providers.base import LLMProvider
from app.security.rate_limit import SlidingWindowRateLimiter
from app.services.chat import ConversationService
from app.services.inference import InferenceEngine, InferenceManager
from app.services.model_manager import ModelManager
from app.services.settings_service import SettingsService
from app.services.system_monitor import SystemMonitor


@dataclass
class Container:
    """Application-wide services, created once in the lifespan and stored on app.state."""

    settings: Settings
    db: Database
    provider: LLMProvider
    app_settings: SettingsService
    inference_manager: InferenceManager
    engine: InferenceEngine
    models: ModelManager
    conversations: ConversationService
    monitor: SystemMonitor
    rate_limiter: SlidingWindowRateLimiter
    auth_failure_limiter: SlidingWindowRateLimiter
    started_at: float = field(default_factory=time.time)


def build_container(settings: Settings, provider: LLMProvider) -> Container:
    db = Database(settings.database_url)
    app_settings = SettingsService(db.session_factory)
    manager = InferenceManager(lambda: app_settings.inference.max_concurrent_requests)
    return Container(
        settings=settings,
        db=db,
        provider=provider,
        app_settings=app_settings,
        inference_manager=manager,
        engine=InferenceEngine(provider, manager, db.session_factory, settings.min_free_ram_mb),
        models=ModelManager(provider, settings.model_catalog_path),
        conversations=ConversationService(db.session_factory),
        monitor=SystemMonitor(settings.nvidia_smi_timeout_seconds, settings.metrics_history_size),
        rate_limiter=SlidingWindowRateLimiter(settings.rate_limit_per_minute),
        auth_failure_limiter=SlidingWindowRateLimiter(20),
    )
