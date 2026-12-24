"""The contract's error shape, {error: {code, message, fields}}, for every failure.

Nothing a client submitted is ever copied into an error.
"""

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.contract.common import ErrorCode
from app.contract.rest import ErrorInfo, ErrorResponse, FieldError

_CODES: dict[int, ErrorCode] = {
    400: "validation_error",
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    422: "validation_error",
    429: "rate_limited",
    503: "service_unavailable",
}

# Pydantic error types whose message is built from the model, never from the input.
_SAFE_MESSAGES = {
    "bool_type",
    "greater_than_equal",
    "int_type",
    "less_than_equal",
    "literal_error",
    "missing",
    "string_pattern_mismatch",
    "string_too_long",
    "string_too_short",
    "string_type",
    "value_error",  # raised by our own validators
}


class ApiError(Exception):
    def __init__(
        self,
        status: int,
        code: ErrorCode,
        message: str,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.headers = headers


def errors(*statuses: int) -> dict[int | str, dict[str, Any]]:
    """The `responses` of a route, matching app/contract/routes.py."""
    return {status: {"model": ErrorResponse} for status in (*statuses, 401, 422)}


def error_response(
    status: int,
    code: ErrorCode,
    message: str,
    fields: list[FieldError] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    body = ErrorResponse(error=ErrorInfo(code=code, message=message, fields=fields or []))
    return JSONResponse(body.model_dump(mode="json"), status, headers=headers)


def _field_error(error: dict[str, Any]) -> FieldError:
    loc = [str(part) for part in error["loc"]]
    if loc and loc[0] in ("body", "query", "path", "header", "cookie"):
        loc = loc[1:] or loc
    kind = error["type"]
    if kind == "extra_forbidden":
        # The name of an unknown field was chosen by the client, so it is not repeated.
        loc = loc[:-1]
        message = "Unknown field."
    elif kind in _SAFE_MESSAGES:
        message = error["msg"]
    else:
        message = "Invalid value."
    return FieldError(field=".".join(loc) or "body", message=message)


async def _api_error(_: Request, error: ApiError) -> JSONResponse:
    return error_response(error.status, error.code, error.message, headers=error.headers)


async def _validation_error(_: Request, error: RequestValidationError) -> JSONResponse:
    fields = [_field_error(item) for item in error.errors()]
    return error_response(422, "validation_error", "The request is not valid.", fields)


async def _http_error(_: Request, error: HTTPException) -> JSONResponse:
    fallback: ErrorCode = "internal_error" if error.status_code >= 500 else "validation_error"
    return error_response(
        error.status_code,
        _CODES.get(error.status_code, fallback),
        str(error.detail),
        headers=error.headers,
    )


async def _unexpected_error(_: Request, __: Exception) -> JSONResponse:
    # Starlette raises the exception again afterwards, so the server still logs it.
    return error_response(500, "internal_error", "Something went wrong.")


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ApiError, _api_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(HTTPException, _http_error)
    app.add_exception_handler(Exception, _unexpected_error)
