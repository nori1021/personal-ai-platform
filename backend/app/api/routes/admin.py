from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.api.deps import AdminPrincipal, ContainerDep, DbDep, Principal, ReadPrincipal, authenticate
from app.database.models import ApiKey, AuditLog, InferenceRun, RequestLog
from app.schemas.admin import ApiKeyCreate, ApiKeyCreated, ApiKeyOut, InferenceSettingsUpdate, WhoAmI
from app.schemas.common import iso_utc
from app.security.api_keys import SCOPE_DESCRIPTIONS, create_api_key, revoke_api_key
from app.services.audit import record_audit
from app.services.settings_service import InferenceSettings

router = APIRouter(tags=["administration"])


@router.get("/auth/me")
def whoami(principal: Annotated[Principal, Depends(authenticate)]) -> WhoAmI:
    return WhoAmI(key_id=principal.key_id, name=principal.name, scopes=principal.scopes)


@router.get("/settings")
def get_settings(_: ReadPrincipal, container: ContainerDep) -> InferenceSettings:
    return container.app_settings.inference


@router.put("/settings")
def update_settings(body: InferenceSettingsUpdate, principal: AdminPrincipal, container: ContainerDep,
                    db: DbDep) -> InferenceSettings:
    changes = body.model_dump(exclude_unset=True, exclude_none=True)
    updated = container.app_settings.update_inference(changes)
    record_audit(db, "settings.update", actor=principal.name, detail={"changed": sorted(changes)})
    return updated


@router.get("/api-keys/scopes")
def list_scopes(_: AdminPrincipal) -> dict[str, str]:
    return SCOPE_DESCRIPTIONS


@router.get("/api-keys")
def list_api_keys(_: AdminPrincipal, db: DbDep) -> list[ApiKeyOut]:
    keys = db.scalars(select(ApiKey).order_by(ApiKey.created_at.desc())).all()
    return [ApiKeyOut.model_validate(k) for k in keys]


@router.post("/api-keys", status_code=201)
def create_key(body: ApiKeyCreate, principal: AdminPrincipal, db: DbDep) -> ApiKeyCreated:
    created = create_api_key(db, body.name, body.scopes)
    record_audit(db, "api_key.create", actor=principal.name,
                 detail={"key_id": created.record.id, "name": created.record.name,
                         "scopes": created.record.scopes})
    return ApiKeyCreated(**ApiKeyOut.model_validate(created.record).model_dump(), key=created.raw_key)


@router.post("/api-keys/{key_id}/revoke")
def revoke_key(key_id: str, principal: AdminPrincipal, db: DbDep) -> ApiKeyOut:
    record = revoke_api_key(db, key_id)
    record_audit(db, "api_key.revoke", actor=principal.name, detail={"key_id": key_id})
    return ApiKeyOut.model_validate(record)


@router.get("/logs")
def get_logs(_: AdminPrincipal, db: DbDep,
             kind: Literal["audit", "requests", "inference"] = "audit",
             limit: Annotated[int, Query(ge=1, le=500)] = 100) -> list[dict]:
    if kind == "requests":
        rows = db.scalars(select(RequestLog).order_by(RequestLog.id.desc()).limit(limit)).all()
        return [
            {"method": r.method, "path": r.path, "status_code": r.status_code,
             "duration_ms": r.duration_ms, "api_key_id": r.api_key_id, "created_at": iso_utc(r.created_at)}
            for r in rows
        ]
    if kind == "inference":
        runs = db.scalars(select(InferenceRun).order_by(InferenceRun.created_at.desc()).limit(limit)).all()
        return [
            {"id": r.id, "source": r.source, "model": r.model, "provider": r.provider, "status": r.status,
             "error_code": r.error_code, "total_time_ms": r.total_time_ms,
             "tokens_per_second": r.tokens_per_second, "created_at": iso_utc(r.created_at)}
            for r in runs
        ]
    logs = db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(limit)).all()
    return [
        {"event": log.event, "actor": log.actor, "detail": log.detail, "created_at": iso_utc(log.created_at)}
        for log in logs
    ]
