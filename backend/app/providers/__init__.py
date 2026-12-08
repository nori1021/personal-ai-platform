from app.core.config import Settings
from app.providers.base import LLMProvider
from app.providers.mock import MockProvider
from app.providers.ollama import OllamaProvider


def create_provider(settings: Settings) -> LLMProvider:
    """Only local providers are available. There is no automatic fallback to a cloud LLM."""
    if settings.llm_provider == "mock":
        return MockProvider()
    return OllamaProvider(settings.ollama_base_url)
