import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.errors import NotFoundError, ValidationFailed
from app.database.models import Conversation, Message
from app.providers.base import ChatMessage, GenerationOptions
from app.services.inference import InferenceEngine, StreamEvent

TITLE_MAX_CHARS = 60
# Rough characters-per-token ratio used only to trim history before sending it to the model.
# Japanese text is denser than English, so stay conservative.
CHARS_PER_TOKEN_ESTIMATE = 2.5


def make_title(text: str) -> str:
    title = " ".join(text.split())
    if len(title) > TITLE_MAX_CHARS:
        title = title[: TITLE_MAX_CHARS - 1].rstrip() + "…"
    return title or "New chat"


def build_history(system_prompt: str | None, messages: list[Message],
                  context_window: int, max_output_tokens: int) -> list[ChatMessage]:
    """Keep the system prompt and the newest messages that fit in the context budget."""
    budget_chars = int(max(context_window - max_output_tokens, 128) * CHARS_PER_TOKEN_ESTIMATE)
    history: list[ChatMessage] = []
    used = len(system_prompt or "")
    for message in reversed(messages):
        if message.role not in ("user", "assistant") or message.status == "error" or not message.content:
            continue
        cost = len(message.content)
        if history and used + cost > budget_chars:
            break
        history.append(ChatMessage(role=message.role, content=message.content))  # type: ignore[arg-type]
        used += cost
    history.reverse()
    if system_prompt:
        history.insert(0, ChatMessage(role="system", content=system_prompt))
    return history


class ConversationService:
    def __init__(self, session_factory: sessionmaker[Session]):
        self.session_factory = session_factory

    def list_recent(self, db: Session, limit: int = 100) -> list[tuple[Conversation, int]]:
        count = (
            select(Message.conversation_id, func.count(Message.id).label("n"))
            .group_by(Message.conversation_id).subquery()
        )
        rows = db.execute(
            select(Conversation, func.coalesce(count.c.n, 0))
            .outerjoin(count, count.c.conversation_id == Conversation.id)
            .order_by(Conversation.updated_at.desc())
            .limit(limit)
        ).all()
        return [(row[0], int(row[1])) for row in rows]

    def get(self, db: Session, conversation_id: str) -> Conversation:
        conversation = db.get(Conversation, conversation_id)
        if conversation is None:
            raise NotFoundError("Conversation not found")
        return conversation

    def create(self, db: Session, title: str | None, model: str | None,
               system_prompt: str | None) -> Conversation:
        conversation = Conversation(
            title=make_title(title or ""), model=model, system_prompt=system_prompt or None
        )
        db.add(conversation)
        db.commit()
        return conversation

    def update(self, db: Session, conversation_id: str, changes: dict) -> Conversation:
        conversation = self.get(db, conversation_id)
        if "title" in changes and changes["title"] is not None:
            conversation.title = make_title(changes["title"])
        if "model" in changes:
            conversation.model = changes["model"] or None
        if "system_prompt" in changes:
            conversation.system_prompt = changes["system_prompt"] or None
        conversation.updated_at = datetime.now(UTC)
        db.commit()
        return conversation

    def delete(self, db: Session, conversation_id: str) -> None:
        conversation = self.get(db, conversation_id)
        db.delete(conversation)
        db.commit()

    def add_user_message(self, db: Session, conversation: Conversation, content: str) -> Message:
        if not content.strip():
            raise ValidationFailed("Message must not be empty")
        message = Message(conversation_id=conversation.id, role="user", content=content)
        db.add(message)
        if conversation.title == "New chat":
            conversation.title = make_title(content)
        conversation.updated_at = datetime.now(UTC)
        db.commit()
        return message

    def remove_trailing_assistant(self, db: Session, conversation: Conversation) -> None:
        """For regeneration: drop assistant messages after the last user message."""
        messages = list(conversation.messages)
        last_user_index = max((i for i, m in enumerate(messages) if m.role == "user"), default=None)
        if last_user_index is None:
            raise ValidationFailed("Nothing to regenerate: the conversation has no user message")
        trailing = [m.id for m in messages[last_user_index + 1:]]
        if trailing:
            db.execute(delete(Message).where(Message.id.in_(trailing)))
            db.commit()
            db.expire(conversation, ["messages"])

    async def stream_reply(self, engine: InferenceEngine, *, conversation_id: str, model: str,
                           history: list[ChatMessage], options: GenerationOptions,
                           api_key_id: str | None) -> AsyncIterator[StreamEvent]:
        """Stream an assistant reply and persist it whatever the outcome (done, error, cancel, disconnect)."""
        parts: list[str] = []
        final: StreamEvent | None = None
        try:
            async for event in engine.stream(
                model=model, messages=history, options=options, source="conversation",
                api_key_id=api_key_id,
            ):
                if event.type == "token":
                    parts.append(event.data["content"])
                elif event.type in ("completed", "cancelled", "error"):
                    final = event
                yield event
        finally:
            self._save_reply(conversation_id, model, engine.provider.is_mock, "".join(parts), final)

    def _save_reply(self, conversation_id: str, model: str, is_mock: bool, content: str,
                    final: StreamEvent | None) -> None:
        if final is None:
            status, metrics = "cancelled", None
        elif final.type == "error":
            status = "error"
            metrics = {**(final.data.get("metrics") or {}),
                       "error": {"code": final.data.get("code"), "message": final.data.get("message")}}
        else:
            status = final.type
            metrics = final.data.get("metrics")
        with self.session_factory() as db:
            conversation = db.get(Conversation, conversation_id)
            if conversation is None:
                return
            db.add(Message(
                conversation_id=conversation_id, role="assistant", content=content, status=status,
                model=model, metrics=metrics, is_mock=is_mock,
            ))
            conversation.updated_at = datetime.now(UTC)
            db.commit()


def export_markdown(conversation: Conversation) -> str:
    lines = [f"# {conversation.title}", ""]
    if conversation.system_prompt:
        lines += ["> System prompt:", ">", *[f"> {line}" for line in conversation.system_prompt.splitlines()], ""]
    for message in conversation.messages:
        heading = "User" if message.role == "user" else f"Assistant ({message.model or 'unknown model'})"
        if message.is_mock:
            heading += " [MOCK]"
        if message.status != "completed":
            heading += f" [{message.status}]"
        lines += [f"## {heading}", "", message.content, ""]
    return "\n".join(lines)


def export_json(conversation: Conversation) -> str:
    return json.dumps({
        "id": conversation.id,
        "title": conversation.title,
        "model": conversation.model,
        "system_prompt": conversation.system_prompt,
        "created_at": conversation.created_at.isoformat(),
        "messages": [
            {
                "role": m.role, "content": m.content, "status": m.status, "model": m.model,
                "is_mock": m.is_mock, "metrics": m.metrics, "created_at": m.created_at.isoformat(),
            }
            for m in conversation.messages
        ],
    }, ensure_ascii=False, indent=2)
