import time
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter
from sqlalchemy import func, select

from app import __version__
from app.api.deps import ContainerDep, DbDep, ReadPrincipal
from app.database.models import InferenceRun, RequestLog
from app.providers.base import ProviderError
from app.schemas.common import iso_utc
from app.services.inference import describe_processor

router = APIRouter(tags=["system"])


@router.get("/health")
async def health(container: ContainerDep) -> dict:
    """Unauthenticated liveness probe. Deliberately exposes no system details."""
    llm = await container.provider.health_check()
    return {
        "status": "ok",
        "version": __version__,
        "llm_connected": llm.ok,
        "mock_mode": container.provider.is_mock,
    }


@router.get("/system/status")
async def system_status(_: ReadPrincipal, container: ContainerDep, db: DbDep) -> dict:
    snapshot = await container.monitor.snapshot()
    health = await container.provider.health_check()
    active_model = container.app_settings.inference.default_model

    running: list[dict] = []
    if health.ok:
        try:
            for item in await container.provider.list_running():
                running.append({
                    "name": item.name,
                    "size_bytes": item.size_bytes,
                    "size_vram_bytes": item.size_vram_bytes,
                    "gpu_offload_percent": item.gpu_offload_percent,
                    "processor": describe_processor(item.gpu_offload_percent),
                    "expires_at": item.expires_at,
                })
        except ProviderError:
            running = []
    active_loaded = any(r["name"] in (active_model, f"{active_model}:latest") for r in running)

    since = datetime.now(UTC) - timedelta(hours=24)
    request_count, avg_latency = db.execute(
        select(func.count(RequestLog.id), func.avg(RequestLog.duration_ms))
        .where(RequestLog.created_at >= since)
    ).one()
    inference_count, avg_total, avg_tps = db.execute(
        select(func.count(InferenceRun.id), func.avg(InferenceRun.total_time_ms),
               func.avg(InferenceRun.tokens_per_second))
        .where(InferenceRun.created_at >= since, InferenceRun.status == "completed")
    ).one()
    recent = db.scalars(select(InferenceRun).order_by(InferenceRun.created_at.desc()).limit(10)).all()

    return {
        "server": {
            "status": "ok",
            "version": __version__,
            "uptime_seconds": round(time.time() - container.started_at),
            "provider": container.provider.name,
            "mock_mode": container.provider.is_mock,
        },
        "ollama": {
            "connected": health.ok,
            "version": health.version,
            "error": health.error,
            "base_url": container.settings.ollama_base_url if not container.provider.is_mock else None,
        },
        "active_model": active_model,
        "active_model_loaded": active_loaded,
        "running_models": running,
        "system": snapshot.to_dict(),
        "stats_24h": {
            "api_requests": request_count,
            "avg_api_latency_ms": round(avg_latency, 1) if avg_latency is not None else None,
            "completed_inferences": inference_count,
            "avg_inference_time_ms": round(avg_total, 1) if avg_total is not None else None,
            "avg_tokens_per_second": round(avg_tps, 2) if avg_tps is not None else None,
        },
        "active_requests": len(container.inference_manager.active),
        "queued_requests": container.inference_manager.waiting,
        "recent_inference": [
            {
                "id": run.id,
                "source": run.source,
                "model": run.model,
                "status": run.status,
                "error_code": run.error_code,
                "total_time_ms": run.total_time_ms,
                "output_tokens": run.output_tokens,
                "tokens_per_second": run.tokens_per_second,
                "processor": describe_processor(run.gpu_offload_percent),
                "created_at": iso_utc(run.created_at),
            }
            for run in recent
        ],
    }


@router.get("/system/history")
async def system_history(_: ReadPrincipal, container: ContainerDep, db: DbDep) -> dict:
    runs = db.scalars(
        select(InferenceRun)
        .where(InferenceRun.status == "completed")
        .order_by(InferenceRun.created_at.desc())
        .limit(100)
    ).all()
    return {
        "interval_seconds": container.settings.metrics_interval_seconds,
        "points": list(container.monitor.history),
        "inference": [
            {
                "timestamp": iso_utc(run.created_at),
                "model": run.model,
                "tokens_per_second": run.tokens_per_second,
                "total_time_ms": run.total_time_ms,
                "time_to_first_token_ms": run.time_to_first_token_ms,
            }
            for run in reversed(runs)
        ],
    }
