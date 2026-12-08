import json
from collections.abc import AsyncIterator

from fastapi.responses import StreamingResponse

from app.core.errors import AppError
from app.services.inference import StreamEvent

SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}


def format_sse(event: StreamEvent) -> str:
    return f"event: {event.type}\ndata: {json.dumps(event.data, ensure_ascii=False)}\n\n"


def sse_response(events: AsyncIterator[StreamEvent]) -> StreamingResponse:
    async def body() -> AsyncIterator[str]:
        async for event in events:
            yield format_sse(event)

    return StreamingResponse(body(), media_type="text/event-stream", headers=SSE_HEADERS)


async def collect(events: AsyncIterator[StreamEvent]) -> dict:
    """Consume a stream for non-streaming API calls. Raises AppError on failure."""
    request_id = ""
    model = ""
    is_mock = False
    async for event in events:
        if event.type == "start":
            request_id, model, is_mock = event.data["request_id"], event.data["model"], event.data["is_mock"]
        elif event.type == "error":
            raise AppError(
                event.data.get("message", "Inference failed"),
                code=event.data.get("code"),
                status_code=event.data.get("http_status", 502),
            )
        elif event.type in ("completed", "cancelled"):
            return {
                "request_id": request_id,
                "model": model,
                "content": event.data["content"],
                "status": event.type,
                "is_mock": is_mock,
                "metrics": event.data["metrics"],
            }
    raise AppError("Inference ended without a result", code="LLM_ERROR", status_code=502)
