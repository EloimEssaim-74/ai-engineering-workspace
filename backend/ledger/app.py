"""Run with uvicorn ledger.app:make_app --factory from backend/."""
import logging

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from .contracts import APIError, parse_json, validate_expense, validate_query, today
from .repository import Settings, Ledger

log = logging.getLogger(__name__)


class ExpenseResponse(BaseModel):
    id: str
    amount_cents: int
    spent_on: str
    note: str | None
    created_at: str


class ListResponse(BaseModel):
    items: list[ExpenseResponse]
    total: int


class ErrorDetail(BaseModel):
    code: str
    message: str
    fields: dict[str, str]


class ErrorResponse(BaseModel):
    error: ErrorDetail


# Explicit schemas document the raw wire validation without letting automatic
# coercion or FastAPI validation change the required 415 -> 400 -> 422 ordering.
POST_SCHEMA = {
    "parameters": [{"name": "Idempotency-Key", "in": "header", "required": True,
                    "schema": {"type": "string", "pattern": "^[A-Za-z0-9._:-]{1,64}$"}}],
    "requestBody": {"required": True, "content": {"application/json": {"schema": {
        "type": "object", "additionalProperties": False, "required": ["amount_cents", "spent_on"],
        "properties": {"amount_cents": {"type": "integer", "minimum": 1, "maximum": 100000000},
                       "spent_on": {"type": "string", "format": "date", "description": "Asia/Shanghai 今天及以前"},
                       "note": {"type": ["string", "null"], "description": "去首尾空白后最多 200 字符"}}}}}},
}
GET_SCHEMA = {"parameters": [
    {"name": k, "in": "query", "required": False, "schema": spec}
    for k, spec in (
        ("date_from", {"type": "string", "format": "date"}),
        ("date_to", {"type": "string", "format": "date"}),
        ("limit", {"type": "integer", "minimum": 1, "maximum": 100, "default": 20}),
        ("offset", {"type": "integer", "minimum": 0, "maximum": 2147483647, "default": 0}),
    )
]}


def response(body, status=200):
    return JSONResponse(body, status_code=status, media_type="application/json; charset=utf-8")


def internal_error(exc):
    # Avoid logging database parameters, SQL text, exception payload or request data.
    log.error("ledger operation failed: %s", type(exc).__name__)
    return APIError(500, "INTERNAL_ERROR", "内部错误")


def database_operation(operation, *args):
    try:
        return operation(*args)
    except APIError:
        raise
    except Exception as exc:
        raise internal_error(exc) from None


def make_app(settings=None, *, business_today=today):
    ledger = Ledger(settings or Settings.from_env())
    app = FastAPI(title="P04 ledger", version="0.3.0")

    @app.exception_handler(APIError)
    async def contract_error(request, exc):
        return response(exc.body, exc.status)

    @app.exception_handler(Exception)
    async def unexpected(request, exc):
        err = internal_error(exc)
        return response(err.body, err.status)

    @app.get("/health", responses={500: {"model": ErrorResponse}})
    def health():
        database_operation(ledger.health)
        return response({"status": "ok"})

    @app.post("/expenses", status_code=201, response_model=ExpenseResponse,
              responses={200: {"model": ExpenseResponse},
                         **{code: {"model": ErrorResponse} for code in (400, 409, 415, 422, 500)}},
              openapi_extra=POST_SCHEMA)
    async def create(request: Request):
        body = parse_json(request.headers.get("content-type"), await request.body())
        keys = request.headers.getlist("idempotency-key")
        expense = validate_expense(keys[0] if len(keys) == 1 else None, body, business_today())
        status, result = await run_in_threadpool(database_operation, ledger.create, expense)
        return response(ExpenseResponse(**result).model_dump(), status)

    @app.get("/expenses", response_model=ListResponse,
             responses={code: {"model": ErrorResponse} for code in (422, 500)},
             openapi_extra=GET_SCHEMA)
    def list_expenses(request: Request):
        query = validate_query(request.query_params)
        return response(ListResponse(**database_operation(ledger.list, query)).model_dump())

    return app
