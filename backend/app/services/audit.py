import logging

from sqlalchemy.orm import Session, sessionmaker

from app.core.logging import redact
from app.database.models import AuditLog

logger = logging.getLogger("pap.audit")


def _sanitize(detail: dict | None) -> dict | None:
    if detail is None:
        return None
    return {key: redact(value) if isinstance(value, str) else value for key, value in detail.items()}


def record_audit(db: Session, event: str, actor: str | None = None, detail: dict | None = None) -> None:
    db.add(AuditLog(event=event, actor=actor, detail=_sanitize(detail)))
    db.commit()
    logger.info("audit event=%s actor=%s", event, actor)


def record_audit_with(session_factory: sessionmaker[Session], event: str, actor: str | None = None,
                      detail: dict | None = None) -> None:
    with session_factory() as db:
        record_audit(db, event, actor, detail)
