import logging
import time

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.database.models import RequestLog

logger = logging.getLogger("pap.requests")


class RequestLogMiddleware:
    """Pure ASGI middleware (streaming-safe). Logs method, path, status and latency — never headers or bodies."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not scope["path"].startswith("/api/"):
            await self.app(scope, receive, send)
            return

        started = time.perf_counter()
        status_holder = {"status": 500}

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                status_holder["status"] = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            # For streaming responses this measures the full stream duration.
            duration_ms = round((time.perf_counter() - started) * 1000, 1)
            self._store(scope, status_holder["status"], duration_ms)

    @staticmethod
    def _store(scope: Scope, status: int, duration_ms: float) -> None:
        app = scope.get("app")
        container = getattr(getattr(app, "state", None), "container", None)
        if container is None:
            return
        state = scope.get("state") or {}
        try:
            with container.db.session() as db:
                db.add(RequestLog(
                    method=scope["method"][:8],
                    path=scope["path"][:255],
                    status_code=status,
                    duration_ms=duration_ms,
                    api_key_id=state.get("api_key_id"),
                ))
                db.commit()
        except Exception:  # noqa: BLE001 - logging must not break requests
            logger.exception("Failed to store request log")
