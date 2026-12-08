from dataclasses import asdict

from fastapi import APIRouter

from app.api.deps import ContainerDep, DbDep, ModelsPrincipal, ReadPrincipal
from app.core.errors import ValidationFailed
from app.schemas.admin import ModelRequest
from app.schemas.common import OkResponse
from app.services.audit import record_audit
from app.services.inference import describe_processor

router = APIRouter(prefix="/models", tags=["models"])


@router.get("")
async def list_models(_: ReadPrincipal, container: ContainerDep) -> dict:
    installed = await container.models.installed()
    running = await container.models.running()
    running_by_name = {r.name: r for r in running}
    installed_names = {m.name for m in installed}
    active = container.app_settings.inference.default_model
    return {
        "provider": container.provider.name,
        "is_mock": container.provider.is_mock,
        "active_model": active,
        "active_model_installed": active in installed_names or f"{active}:latest" in installed_names,
        "installed": [
            {
                **asdict(m),
                "loaded": m.name in running_by_name,
                "is_active": m.name in (active, f"{active}:latest"),
            }
            for m in installed
        ],
        "running": [
            {
                **asdict(r),
                "gpu_offload_percent": r.gpu_offload_percent,
                "processor": describe_processor(r.gpu_offload_percent),
            }
            for r in running
        ],
        "catalog": [
            {**item, "installed": item["name"] in installed_names}
            for item in container.models.catalog()
        ],
        "pulls": container.models.pulls(),
    }


@router.post("/pull", status_code=202)
async def pull_model(body: ModelRequest, principal: ModelsPrincipal, container: ContainerDep,
                     db: DbDep) -> dict:
    state = container.models.start_pull(body.model)
    record_audit(db, "model.pull", actor=principal.name, detail={"model": body.model})
    return state.to_dict()


@router.get("/pulls")
async def list_pulls(_: ReadPrincipal, container: ContainerDep) -> list[dict]:
    return container.models.pulls()


@router.post("/pulls/cancel")
async def cancel_pull(body: ModelRequest, _: ModelsPrincipal, container: ContainerDep) -> OkResponse:
    if not container.models.cancel_pull(body.model):
        raise ValidationFailed("No download in progress for this model")
    return OkResponse()


@router.post("/load")
async def load_model(body: ModelRequest, principal: ModelsPrincipal, container: ContainerDep,
                     db: DbDep) -> OkResponse:
    container.engine.preflight()
    options = container.app_settings.inference.generation_options()
    await container.models.load(body.model, options)
    record_audit(db, "model.load", actor=principal.name, detail={"model": body.model})
    return OkResponse()


@router.post("/unload")
async def unload_model(body: ModelRequest, principal: ModelsPrincipal, container: ContainerDep,
                       db: DbDep) -> OkResponse:
    await container.models.unload(body.model)
    record_audit(db, "model.unload", actor=principal.name, detail={"model": body.model})
    return OkResponse()


@router.put("/active")
async def set_active_model(body: ModelRequest, principal: ModelsPrincipal, container: ContainerDep,
                           db: DbDep) -> dict:
    installed = {m.name for m in await container.models.installed()}
    if body.model not in installed and f"{body.model}:latest" not in installed:
        raise ValidationFailed(f"Model '{body.model}' is not installed")
    previous = container.app_settings.inference.default_model
    container.app_settings.update_inference({"default_model": body.model})
    record_audit(db, "model.activate", actor=principal.name,
                 detail={"model": body.model, "previous": previous})
    return {"active_model": body.model}


@router.delete("/{model:path}")
async def delete_model(model: str, principal: ModelsPrincipal, container: ContainerDep,
                       db: DbDep) -> OkResponse:
    if any(r.model == model for r in container.inference_manager.active):
        raise ValidationFailed("The model is currently generating a response")
    await container.models.delete(model)
    record_audit(db, "model.delete", actor=principal.name, detail={"model": model})
    return OkResponse()
