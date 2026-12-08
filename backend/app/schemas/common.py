from datetime import UTC, datetime
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, PlainSerializer, StringConstraints

from app.services.settings_service import MODEL_NAME_PATTERN

ModelName = Annotated[str, StringConstraints(pattern=MODEL_NAME_PATTERN)]


def _as_utc(value: datetime | None) -> datetime | None:
    # SQLite drops tzinfo; every stored timestamp is UTC.
    if isinstance(value, datetime) and value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


def iso_utc(value: datetime | None) -> str | None:
    value = _as_utc(value)
    return value.isoformat() if value is not None else None


UtcDatetime = Annotated[
    datetime,
    BeforeValidator(_as_utc),
    PlainSerializer(lambda v: v.isoformat(), return_type=str),
]


class OkResponse(BaseModel):
    ok: bool = True
