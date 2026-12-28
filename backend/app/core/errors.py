"""One error shape for the whole API: {"error": {"code", "message", "fields"?}}."""
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from kombu.exceptions import OperationalError as QueueDown
from redis.exceptions import ConnectionError as RedisDown
from sqlalchemy.exc import OperationalError as DatabaseDown
from starlette.exceptions import HTTPException

from app.core.logging import log


class AppError(Exception):
    def __init__(self, status: int, code: str, message: str, headers: dict | None = None,
                 fields: dict[str, str] | None = None):
        super().__init__(message)
        self.status, self.code, self.message, self.headers, self.fields = status, code, message, headers, fields


def not_found(what: str = "Item") -> AppError:
    return AppError(404, "not_found", f"{what} not found.")


def _body(code: str, message: str, **extra) -> dict:
    return {"error": {"code": code, "message": message, **extra}}


def install(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app(_: Request, exc: AppError):
        return JSONResponse(_body(exc.code, exc.message, **({"fields": exc.fields} if exc.fields else {})), exc.status, headers=exc.headers)

    @app.exception_handler(FileNotFoundError)
    async def _file(_: Request, exc: FileNotFoundError):
        log.error("stored_file_missing")  # the operator gets an email: a record without its file needs a restore
        return JSONResponse(_body("file_missing", "The stored file could not be found. We have been told and will look into it."), 404)

    @app.exception_handler(HTTPException)
    async def _http(_: Request, exc: HTTPException):
        return JSONResponse(_body("http_error", str(exc.detail)), exc.status_code, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError):
        # Only location and message. Pydantic's `input` would echo passwords and document data.
        fields = {".".join(str(p) for p in e["loc"][1:]) or "body": e["msg"].removeprefix("Value error, ")
                  for e in exc.errors()}
        return JSONResponse(_body("validation_error", "Check the highlighted fields.", fields=fields), 422)

    @app.exception_handler(DatabaseDown)
    @app.exception_handler(QueueDown)
    @app.exception_handler(RedisDown)
    async def _outage(request: Request, exc: Exception):
        log.error("dependency_unavailable", path=request.url.path, error_type=type(exc).__name__)
        return JSONResponse(_body("unavailable", "The service is temporarily unavailable. Please try again."), 503, headers={"Retry-After": "10"})

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception):
        log.error("unhandled_error", path=request.url.path, error_type=type(exc).__name__, exc_info=exc)
        return JSONResponse(_body("internal_error", "Something went wrong on our side. Please try again."), 500)
