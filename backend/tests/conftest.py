from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.providers.base import LLMProvider
from app.providers.mock import MOCK_MODEL, MockProvider
from app.security.api_keys import create_api_key


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        database_url=f"sqlite:///{(tmp_path / 'test.db').as_posix()}",
        log_dir=tmp_path / "logs",
        frontend_dist=tmp_path / "no-frontend",
        llm_provider="mock",
        rate_limit_per_minute=1000,
        min_free_ram_mb=0,
    )


@pytest.fixture
def make_client(settings: Settings) -> Iterator[Callable[..., TestClient]]:
    clients: list[TestClient] = []

    def factory(provider: LLMProvider | None = None, **overrides) -> TestClient:
        app_settings = settings.model_copy(update=overrides) if overrides else settings
        app = create_app(app_settings, provider or MockProvider(), start_sampler=False)
        client = TestClient(app)
        client.__enter__()
        clients.append(client)
        if isinstance(client.app.state.container.provider, MockProvider):
            client.app.state.container.app_settings.update_inference({"default_model": MOCK_MODEL})
        return client

    yield factory
    for client in clients:
        client.__exit__(None, None, None)


def issue_key(client: TestClient, scopes: list[str], name: str = "test") -> str:
    container = client.app.state.container
    with container.db.session() as db:
        return create_api_key(db, name, scopes).raw_key


def auth(key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {key}"}


@pytest.fixture
def client(make_client) -> TestClient:
    return make_client()


@pytest.fixture
def admin_headers(client: TestClient) -> dict[str, str]:
    return auth(issue_key(client, ["admin"], "admin"))


def parse_sse(text: str) -> list[tuple[str, dict]]:
    import json

    events = []
    for block in text.strip().split("\n\n"):
        event_type, data = "message", ""
        for line in block.splitlines():
            if line.startswith("event: "):
                event_type = line[7:]
            elif line.startswith("data: "):
                data += line[6:]
        if data:
            events.append((event_type, json.loads(data)))
    return events
