import asyncio

import pytest
from sqlalchemy import select

from app.core.errors import ServerBusy
from app.database.models import InferenceRun
from app.database.session import Base, Database
from app.providers.base import ChatMessage, GenerationOptions
from app.providers.mock import MOCK_MODEL, MockProvider
from app.services.inference import InferenceEngine, InferenceManager, describe_processor

MESSAGES = [ChatMessage(role="user", content="one two three four five six seven eight")]


def make_engine(tmp_path, delay=0.0, limit=1):
    database = Database(f"sqlite:///{(tmp_path / 'engine.db').as_posix()}")
    Base.metadata.create_all(database.engine)
    manager = InferenceManager(lambda: limit)
    return InferenceEngine(MockProvider(token_delay_seconds=delay), manager, database.session_factory, 0), database


def test_cancel_stops_generation_and_is_recorded(tmp_path):
    engine, database = make_engine(tmp_path, delay=0.05)

    async def scenario():
        events = []
        async for event in engine.stream(model=MOCK_MODEL, messages=MESSAGES,
                                         options=GenerationOptions(), source="test"):
            events.append(event)
            if event.type == "token" and len(events) == 3:
                assert engine.manager.cancel(events[0].data["request_id"])
        return events

    events = asyncio.run(scenario())
    assert events[-1].type == "cancelled"
    assert sum(1 for e in events if e.type == "token") < 10
    assert engine.manager.active == []
    with database.session() as db:
        assert db.scalar(select(InferenceRun.status)) == "cancelled"


def test_timeout_produces_error_event(tmp_path):
    engine, database = make_engine(tmp_path, delay=0.5)

    async def scenario():
        return [e async for e in engine.stream(
            model=MOCK_MODEL, messages=MESSAGES, options=GenerationOptions(timeout_seconds=0.2), source="t")]

    events = asyncio.run(scenario())
    assert events[-1].type == "error" and events[-1].data["code"] == "LLM_TIMEOUT"
    with database.session() as db:
        assert db.scalar(select(InferenceRun.status)) == "timeout"


def test_closing_stream_early_releases_slot_and_marks_cancelled(tmp_path):
    engine, database = make_engine(tmp_path, delay=0.05)

    async def scenario():
        stream = engine.stream(model=MOCK_MODEL, messages=MESSAGES, options=GenerationOptions(), source="t")
        async for event in stream:
            if event.type == "token":
                break
        await stream.aclose()  # what happens when an HTTP client disconnects

    asyncio.run(scenario())
    assert engine.manager.active == []
    with database.session() as db:
        assert db.scalar(select(InferenceRun.status)) == "cancelled"


def test_concurrency_limit_serializes_requests(tmp_path):
    manager = InferenceManager(lambda: 1)

    async def scenario():
        async with manager.slot(model="m", source="a", wait_timeout=1):
            with pytest.raises(ServerBusy):
                async with manager.slot(model="m", source="b", wait_timeout=0.1):
                    pass
        async with manager.slot(model="m", source="c", wait_timeout=0.1):
            return True

    assert asyncio.run(scenario())


def test_describe_processor():
    assert describe_processor(None) is None
    assert describe_processor(100.0) == "GPU"
    assert describe_processor(0.0) == "CPU"
    assert describe_processor(72.4) == "GPU+CPU (72% on GPU)"
