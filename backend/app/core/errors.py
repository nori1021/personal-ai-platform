from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


class UTF8JSONResponse(JSONResponse):
    # Windows PowerShell 5.1 decodes JSON without an explicit charset as ISO-8859-1.
    media_type = "application/json; charset=utf-8"


class AppError(Exception):
    """Error with a stable machine-readable code, returned as `{"error": {...}}`."""

    status_code = 500
    code = "INTERNAL_ERROR"

    def __init__(self, message: str, *, code: str | None = None, status_code: int | None = None):
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code
        if status_code is not None:
            self.status_code = status_code

    def to_dict(self) -> dict:
        return {"code": self.code, "message": self.message, "http_status": self.status_code}


class NotFoundError(AppError):
    status_code = 404
    code = "NOT_FOUND"


class ValidationFailed(AppError):
    status_code = 422
    code = "VALIDATION_ERROR"


class AuthenticationError(AppError):
    status_code = 401
    code = "UNAUTHORIZED"


class PermissionDenied(AppError):
    status_code = 403
    code = "FORBIDDEN"


class RateLimited(AppError):
    status_code = 429
    code = "RATE_LIMITED"


class ServerBusy(AppError):
    status_code = 429
    code = "SERVER_BUSY"


class InsufficientMemory(AppError):
    status_code = 503
    code = "INSUFFICIENT_MEMORY"


class LLMUnavailable(AppError):
    status_code = 503
    code = "LLM_UNAVAILABLE"


class LLMTimeout(AppError):
    status_code = 504
    code = "LLM_TIMEOUT"


class ModelNotFound(AppError):
    status_code = 404
    code = "MODEL_NOT_FOUND"


class LLMError(AppError):
    status_code = 502
    code = "LLM_ERROR"


def _error_response(status_code: int, code: str, message: str, details: object = None) -> JSONResponse:
    body: dict = {"error": {"code": code, "message": message}}
    if details is not None:
        body["error"]["details"] = details
    return UTF8JSONResponse(status_code=status_code, content=body)


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError) -> JSONResponse:
        headers = {"Retry-After": "10"} if exc.status_code in (429, 503) else None
        response = _error_response(exc.status_code, exc.code, exc.message)
        if headers:
            response.headers.update(headers)
        return response

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        details = [
            {"loc": list(err.get("loc", [])), "msg": err.get("msg", "")} for err in exc.errors()
        ]
        return _error_response(422, "VALIDATION_ERROR", "Request validation failed", details)

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        return _error_response(exc.status_code, f"HTTP_{exc.status_code}", str(exc.detail))
