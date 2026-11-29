"""One error shape for every response: { "detail", "code", "fields", ...extra }."""

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


class APIError(Exception):
    def __init__(
        self,
        status_code: int,
        code: str,
        detail: str,
        fields: dict[str, str] | None = None,
        **extra: Any,
    ) -> None:
        self.status_code = status_code
        self.code = code
        self.detail = detail
        self.fields = fields or {}
        self.extra = extra


def not_found(what: str = "Resource") -> APIError:
    return APIError(404, "not_found", f"{what} not found")


def invalid_field(field: str, message: str) -> APIError:
    return APIError(422, "validation_error", message, fields={field: message})


def _body(detail: str, code: str, fields: dict[str, str] | None = None, **extra: Any) -> dict:
    return {"detail": detail, "code": code, "fields": fields or {}, **extra}


def _field_path(loc: tuple) -> str:
    # ("body", "artist_id") -> "artist_id"; ("query", "page") -> "page"
    parts = [str(p) for p in loc if p not in ("body", "query", "path", "form")]
    return ".".join(parts) or "request"


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(APIError)
    async def _api_error(_: Request, exc: APIError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_body(exc.detail, exc.code, exc.fields, **exc.extra),
        )

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        fields: dict[str, str] = {}
        for err in exc.errors():
            fields.setdefault(_field_path(tuple(err.get("loc", ()))), err.get("msg", "Invalid value"))
        return JSONResponse(
            status_code=422,
            content=_body("Some fields are invalid", "validation_error", fields),
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_body(str(exc.detail), f"http_{exc.status_code}"),
            headers=getattr(exc, "headers", None),
        )
