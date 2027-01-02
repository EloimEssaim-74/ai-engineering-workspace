"""Native FastAPI routes. connect returns a fresh, application-role connection."""
import secrets
import sqlite3
from contextlib import closing
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException

from app.identity.service import Denied, Identity, digest, require

COOKIE = "__Host-session"
ROUTES = [
    ("POST", "sessions", "login"),
    ("POST", "sessions/switch", "switch"),
    ("DELETE", "sessions/current", "logout"),
    ("POST", "tenants", "create"),
    ("PATCH", "tenants/{tenant}", "configure"),
    ("POST", "members", "member"),
    ("PATCH", "members/{uid}", "member"),
    ("POST", "departments", "department"),
    ("POST", "knowledge-bases", "kb"),
    ("PUT", "knowledge-bases/{kb}/grants", "grants"),
]


def error(code):
    return JSONResponse(dict(code=code, message=HTTPStatus(code).phrase,
                             request_id=secrets.token_hex(12)), status_code=code,
                        headers={"Cache-Control": "no-store"})


def execute(connect, operation, token, data):
    with closing(connect()) as db:
        service = Identity(db)
        if operation == "login":
            return service.login(**data)
        return service.action(token, operation, **data)


def create_app(connect, origin):
    app = FastAPI()

    @app.exception_handler(HTTPException)
    async def http_error(request, exc):
        return error(exc.status_code)

    def handler(operation):
        async def endpoint(request: Request):
            try:
                require(request.headers.get("origin") == origin)
                require(request.headers.get("content-type", "").split(";")[0] == "application/json", 422)
                token = request.cookies.get(COOKIE)
                if operation != "login":
                    require(token, 401)
                    require(secrets.compare_digest(request.headers.get("x-csrf-token", ""),
                                                   digest("csrf:" + token)))
                raw = bytearray()
                async for chunk in request.stream():
                    require(len(raw) + len(chunk) <= 65536, 422)
                    raw.extend(chunk)
                import json
                data = json.loads(raw or b"{}")
                require(isinstance(data, dict), 422)
                data.update(request.path_params)
                result = await run_in_threadpool(execute, connect, operation, token, data)
                issued = result.pop("token", None)
                if issued:
                    result["csrf"] = digest("csrf:" + issued)
                response = JSONResponse(result, headers={"Cache-Control": "no-store"})
                if issued or operation == "logout":
                    response.set_cookie(COOKIE, issued or "", secure=True, httponly=True,
                                        samesite="strict", max_age=None if issued else 0)
                return response
            except Denied as exc:
                return error(exc.status)
            except sqlite3.IntegrityError:
                return error(409)
            except (ValueError, KeyError, TypeError, AttributeError):
                return error(422)
            except Exception as exc:
                return error(409 if getattr(exc, "sqlstate", "") in ("23503","23505","23514") else 503)
        return endpoint

    for method, path, operation in ROUTES:
        app.add_api_route("/api/v1/" + path, handler(operation), methods=[method], name=operation)
    from app.api.ingestion import register
    register(app, connect, origin, error)
    return app
