import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError, ValidationFailed
from app.database.models import ApiKey

KEY_PREFIX = "pap_"

SCOPE_READ = "read"
SCOPE_CHAT = "chat"
SCOPE_MODELS = "models"
SCOPE_ADMIN = "admin"
ALL_SCOPES = (SCOPE_READ, SCOPE_CHAT, SCOPE_MODELS, SCOPE_ADMIN)
SCOPE_DESCRIPTIONS = {
    SCOPE_READ: "Read system status, models, conversations",
    SCOPE_CHAT: "Run inference and manage conversations",
    SCOPE_MODELS: "Download, delete, load and unload models",
    SCOPE_ADMIN: "Everything, including settings, API keys and logs",
}


def hash_key(raw_key: str) -> str:
    # Keys carry 256 bits of randomness, so a fast hash is sufficient (no password stretching needed).
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def generate_raw_key() -> str:
    return KEY_PREFIX + secrets.token_urlsafe(32)


def normalize_scopes(scopes: list[str]) -> list[str]:
    unknown = sorted(set(scopes) - set(ALL_SCOPES))
    if unknown:
        raise ValidationFailed(f"Unknown scopes: {', '.join(unknown)}")
    if not scopes:
        raise ValidationFailed("At least one scope is required")
    return sorted(set(scopes))


def has_scope(granted: list[str], required: str) -> bool:
    return SCOPE_ADMIN in granted or required in granted


@dataclass
class CreatedKey:
    record: ApiKey
    raw_key: str


def create_api_key(db: Session, name: str, scopes: list[str]) -> CreatedKey:
    name = name.strip()
    if not name:
        raise ValidationFailed("Key name is required")
    raw_key = generate_raw_key()
    record = ApiKey(
        name=name[:100],
        prefix=raw_key[: len(KEY_PREFIX) + 6],
        key_hash=hash_key(raw_key),
        scopes=normalize_scopes(scopes),
    )
    db.add(record)
    db.commit()
    return CreatedKey(record=record, raw_key=raw_key)


def find_active_key(db: Session, raw_key: str) -> ApiKey | None:
    if not raw_key.startswith(KEY_PREFIX) or len(raw_key) > 128:
        return None
    record = db.scalar(select(ApiKey).where(ApiKey.key_hash == hash_key(raw_key)))
    if record is None or record.revoked_at is not None:
        return None
    return record


def revoke_api_key(db: Session, key_id: str) -> ApiKey:
    record = db.get(ApiKey, key_id)
    if record is None:
        raise NotFoundError("API key not found")
    if record.revoked_at is None:
        record.revoked_at = datetime.now(UTC)
        db.commit()
    return record


def count_active_keys(db: Session) -> int:
    return len(db.scalars(select(ApiKey.id).where(ApiKey.revoked_at.is_(None))).all())
