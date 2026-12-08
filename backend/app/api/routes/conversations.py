from collections.abc import AsyncIterator
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from fastapi.responses import Response

from app.api.deps import ChatPrincipal, ContainerDep, DbDep, ReadPrincipal
from app.api.streaming import sse_response
from app.core.container import Container
from app.database.models import Conversation
from app.schemas.chat import (
    ConversationCreate,
    ConversationDetail,
    ConversationSummary,
    ConversationUpdate,
    MessageOut,
    RegenerateRequest,
    SendMessageRequest,
)
from app.schemas.common import OkResponse
from app.services.chat import build_history, export_json, export_markdown
from app.services.inference import StreamEvent

router = APIRouter(prefix="/conversations", tags=["conversations"])


def _summary(conversation: Conversation, count: int) -> ConversationSummary:
    return ConversationSummary.model_validate(conversation).model_copy(update={"message_count": count})


def _detail(conversation: Conversation) -> ConversationDetail:
    return ConversationDetail(
        **_summary(conversation, len(conversation.messages)).model_dump(),
        messages=[MessageOut.model_validate(m) for m in conversation.messages],
    )


@router.get("")
def list_conversations(_: ReadPrincipal, container: ContainerDep, db: DbDep,
                       limit: Annotated[int, Query(ge=1, le=500)] = 100) -> list[ConversationSummary]:
    return [_summary(c, n) for c, n in container.conversations.list_recent(db, limit)]


@router.post("", status_code=201)
def create_conversation(body: ConversationCreate, _: ChatPrincipal, container: ContainerDep,
                        db: DbDep) -> ConversationDetail:
    conversation = container.conversations.create(db, body.title, body.model, body.system_prompt)
    return _detail(conversation)


@router.get("/{conversation_id}")
def get_conversation(conversation_id: str, _: ReadPrincipal, container: ContainerDep,
                     db: DbDep) -> ConversationDetail:
    return _detail(container.conversations.get(db, conversation_id))


@router.patch("/{conversation_id}")
def update_conversation(conversation_id: str, body: ConversationUpdate, _: ChatPrincipal,
                        container: ContainerDep, db: DbDep) -> ConversationDetail:
    changes = body.model_dump(exclude_unset=True)
    return _detail(container.conversations.update(db, conversation_id, changes))


@router.delete("/{conversation_id}")
def delete_conversation(conversation_id: str, _: ChatPrincipal, container: ContainerDep,
                        db: DbDep) -> OkResponse:
    container.conversations.delete(db, conversation_id)
    return OkResponse()


@router.get("/{conversation_id}/export")
def export_conversation(conversation_id: str, _: ReadPrincipal, container: ContainerDep, db: DbDep,
                        format: Literal["markdown", "json"] = "markdown") -> Response:
    conversation = container.conversations.get(db, conversation_id)
    safe_id = conversation.id[:8]
    if format == "json":
        content, media_type, ext = export_json(conversation), "application/json", "json"
    else:
        content, media_type, ext = export_markdown(conversation), "text/markdown", "md"
    return Response(
        content=content,
        media_type=f"{media_type}; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="conversation-{safe_id}.{ext}"'},
    )


def _reply_stream(container: Container, conversation: Conversation, model: str, overrides: dict,
                  api_key_id: str, prelude: list[StreamEvent]):  # noqa: ANN202
    settings = container.app_settings.inference
    options = settings.generation_options(**overrides)
    history = build_history(
        conversation.system_prompt or settings.default_system_prompt or None,
        list(conversation.messages), options.context_window, options.max_output_tokens,
    )

    async def events() -> AsyncIterator[StreamEvent]:
        for event in prelude:
            yield event
        async for event in container.conversations.stream_reply(
            container.engine, conversation_id=conversation.id, model=model, history=history,
            options=options, api_key_id=api_key_id,
        ):
            yield event

    return sse_response(events())


@router.post("/{conversation_id}/messages", description="Streams the assistant reply as server-sent events.")
async def send_message(conversation_id: str, body: SendMessageRequest, principal: ChatPrincipal,
                       container: ContainerDep, db: DbDep):
    service = container.conversations
    conversation = service.get(db, conversation_id)
    container.engine.preflight()
    user_message = service.add_user_message(db, conversation, body.content)
    db.refresh(conversation)
    model = body.model or conversation.model or container.app_settings.inference.default_model
    prelude = [StreamEvent("user_message", MessageOut.model_validate(user_message).model_dump(mode="json"))]
    return _reply_stream(container, conversation, model, body.options.model_dump(), principal.key_id, prelude)


@router.post("/{conversation_id}/regenerate", description="Replaces the last assistant reply (SSE).")
async def regenerate(conversation_id: str, body: RegenerateRequest, principal: ChatPrincipal,
                     container: ContainerDep, db: DbDep):
    service = container.conversations
    conversation = service.get(db, conversation_id)
    container.engine.preflight()
    service.remove_trailing_assistant(db, conversation)
    db.refresh(conversation)
    model = body.model or conversation.model or container.app_settings.inference.default_model
    return _reply_stream(container, conversation, model, body.options.model_dump(), principal.key_id, [])
