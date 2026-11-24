import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

log = logging.getLogger("app")


class ApiError(Exception):
    """Raise anywhere; the client always receives {code, message, request_id}."""

    def __init__(
        self, status_code: int, code: str, message: str, fields: dict[str, str] | None = None
    ) -> None:
        self.status_code, self.code, self.message = status_code, code, message
        self.fields = fields  # field name -> message, for forms


def error_response(
    request: Request, status: int, code: str, message: str, fields: dict[str, str] | None = None
) -> JSONResponse:
    rid = getattr(request.state, "request_id", None)
    body: dict[str, object] = {"code": code, "message": message, "request_id": rid}
    if fields:
        body["fields"] = fields
    return JSONResponse(
        body,
        status_code=status,
        headers={"X-Request-ID": rid} if rid else None,
    )


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api(request: Request, exc: ApiError) -> JSONResponse:
        return error_response(request, exc.status_code, exc.code, exc.message, exc.fields)

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return error_response(request, exc.status_code, "http_error", str(exc.detail))

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = exc.errors()
        fields = {".".join(str(p) for p in e["loc"] if p != "body"): e["msg"] for e in errors}
        first_field, first_msg = next(iter(fields.items()))
        message = f"{first_field}: {first_msg}".strip(": ")
        return error_response(request, 422, "validation_error", message, fields)

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        # Details go to logs only; users never see internals.
        rid = getattr(request.state, "request_id", None)
        log.exception("unhandled error", extra={"request_id": rid})
        msg = "Something went wrong. Please try again."
        return error_response(request, 500, "internal_error", msg)
