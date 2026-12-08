from fastapi import APIRouter
from pydantic import BaseModel

from app.api.deps import ChatPrincipal, ContainerDep
from app.api.streaming import collect, sse_response
from app.core.errors import NotFoundError
from app.providers.base import ChatMessage
from app.schemas.chat import ChatCompletionRequest, CompletionResponse, GenerateRequest
from app.schemas.common import OkResponse

router = APIRouter(tags=["chat"])

STREAM_DESCRIPTION = (
    "With `stream: true` the response is `text/event-stream` with events "
    "`start`, `token`, then one of `completed`, `cancelled` or `error`."
)


class ActiveRequestOut(BaseModel):
    request_id: str
    model: str
    source: str
    started_at: str


@router.post("/chat", response_model=CompletionResponse, description=STREAM_DESCRIPTION)
async def chat_completion(body: ChatCompletionRequest, principal: ChatPrincipal, container: ContainerDep):
    settings = container.app_settings.inference
    messages = [ChatMessage(role=m.role, content=m.content) for m in body.messages]
    if settings.default_system_prompt and not any(m.role == "system" for m in messages):
        messages.insert(0, ChatMessage(role="system", content=settings.default_system_prompt))
    container.engine.preflight()
    events = container.engine.stream(
        model=body.model or settings.default_model,
        messages=messages,
        options=settings.generation_options(**body.options.model_dump()),
        source="api.chat",
        api_key_id=principal.key_id,
    )
    if body.stream:
        return sse_response(events)
    return await collect(events)


@router.post("/generate", response_model=CompletionResponse, description=STREAM_DESCRIPTION)
async def generate(body: GenerateRequest, principal: ChatPrincipal, container: ContainerDep):
    settings = container.app_settings.inference
    messages: list[ChatMessage] = []
    system = body.system or settings.default_system_prompt
    if system:
        messages.append(ChatMessage(role="system", content=system))
    messages.append(ChatMessage(role="user", content=body.prompt))
    container.engine.preflight()
    events = container.engine.stream(
        model=body.model or settings.default_model,
        messages=messages,
        options=settings.generation_options(**body.options.model_dump()),
        source="api.generate",
        api_key_id=principal.key_id,
    )
    if body.stream:
        return sse_response(events)
    return await collect(events)


@router.get("/chat/requests")
async def list_active_requests(_: ChatPrincipal, container: ContainerDep) -> list[ActiveRequestOut]:
    return [
        ActiveRequestOut(
            request_id=r.id, model=r.model, source=r.source, started_at=r.started_at.isoformat()
        )
        for r in container.inference_manager.active
    ]


@router.post("/chat/requests/{request_id}/cancel")
async def cancel_request(request_id: str, _: ChatPrincipal, container: ContainerDep) -> OkResponse:
    if not container.inference_manager.cancel(request_id):
        raise NotFoundError("No running request with this id")
    return OkResponse()
