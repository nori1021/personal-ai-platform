from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.container import Container
from app.core.errors import AuthenticationError, PermissionDenied, RateLimited
from app.security.api_keys import find_active_key, has_scope
from app.services.audit import record_audit


def get_container(request: Request) -> Container:
    return request.app.state.container


ContainerDep = Annotated[Container, Depends(get_container)]


def get_db(container: ContainerDep) -> Iterator[Session]:
    with container.db.session() as session:
        yield session


DbDep = Annotated[Session, Depends(get_db)]


@dataclass(frozen=True)
class Principal:
    key_id: str
    name: str
    scopes: list[str]


def _extract_key(request: Request) -> str | None:
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:].strip() or None
    return request.headers.get("x-api-key", "").strip() or None


def authenticate(request: Request, container: ContainerDep, db: DbDep) -> Principal:
    client_ip = request.client.host if request.client else "unknown"
    raw_key = _extract_key(request)
    record = find_active_key(db, raw_key) if raw_key else None
    if record is None:
        allowed, retry_after = container.auth_failure_limiter.check(f"ip:{client_ip}")
        if not allowed:
            raise RateLimited(f"Too many failed authentication attempts. Retry in {retry_after:.0f}s")
        record_audit(db, "auth.failed", actor=client_ip,
                     detail={"path": request.url.path, "reason": "missing" if not raw_key else "invalid"})
        raise AuthenticationError(
            "Missing API key" if not raw_key else "Invalid or revoked API key"
        )

    allowed, retry_after = container.rate_limiter.check(f"key:{record.id}")
    if not allowed:
        raise RateLimited(f"Rate limit exceeded. Retry in {retry_after:.0f}s")

    now = datetime.now(UTC)
    last_used = record.last_used_at
    if last_used is not None and last_used.tzinfo is None:
        last_used = last_used.replace(tzinfo=UTC)
    if last_used is None or now - last_used > timedelta(minutes=1):
        record.last_used_at = now
        db.commit()

    request.state.api_key_id = record.id
    return Principal(key_id=record.id, name=record.name, scopes=list(record.scopes or []))


def require_scope(scope: str):  # noqa: ANN201
    def dependency(principal: Annotated[Principal, Depends(authenticate)]) -> Principal:
        if not has_scope(principal.scopes, scope):
            raise PermissionDenied(f"API key lacks the '{scope}' scope")
        return principal

    return dependency


ReadPrincipal = Annotated[Principal, Depends(require_scope("read"))]
ChatPrincipal = Annotated[Principal, Depends(require_scope("chat"))]
ModelsPrincipal = Annotated[Principal, Depends(require_scope("models"))]
AdminPrincipal = Annotated[Principal, Depends(require_scope("admin"))]
