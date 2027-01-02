"""Native FastAPI routes for M03; raw upload avoids multipart staging files."""
import json
import secrets
import sqlite3
from contextlib import closing

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from app.identity.service import Denied, digest, require
from app.knowledge.parsing import MAX_BYTES
from app.knowledge.service import Ingestion


ROUTES = [
    ("POST", "knowledge-bases/{kb}/documents", "upload"),
    ("GET", "jobs/{job_id}", "job"),
    ("GET", "knowledge-bases/{kb}/versions/{version}/chunks/{ordinal}", "source"),
    ("POST", "jobs/{job_id}/retry", "retry"),
    ("POST", "documents/{doc}/publish", "publish"),
    ("POST", "documents/{doc}/archive", "archive"),
]


def register(app, connect, origin, error):
    def execute(operation, token, data):
        with closing(connect()) as db:
            svc = Ingestion(db)
            if operation == "retry":
                return svc.job(token, retry=True, **data)
            if operation == "archive":
                return svc.publish(token, archive=True, **data)
            return getattr(svc, operation)(token, **data)

    def handler(operation):
        async def endpoint(request: Request):
            try:
                token = request.cookies.get("__Host-session")
                require(token, 401)
                if request.method != "GET":
                    require(request.headers.get("origin") == origin)
                    require(secrets.compare_digest(request.headers.get("x-csrf-token", ""),
                                                   digest("csrf:" + token)))
                else:
                    require(request.headers.get("origin", origin) == origin)
                if operation == "upload":
                    require(request.headers.get("content-type", "").split(";")[0] ==
                            "application/octet-stream", 415)
                    limit = MAX_BYTES
                else:
                    limit = 65536
                raw = bytearray()
                async for part in request.stream():
                    require(len(raw) + len(part) <= limit, 413)
                    raw.extend(part)
                if operation == "upload":
                    data = dict(filename=request.query_params.get("filename"),
                                doc_id=request.query_params.get("document_id"),
                                request_key=request.headers.get("idempotency-key"), raw=bytes(raw))
                elif operation in ("publish", "archive"):
                    require(request.headers.get("content-type", "").split(";")[0] == "application/json", 422)
                    data = json.loads(raw)
                    require(isinstance(data, dict) and set(data) == {"kb","version","expected"}, 422)
                else:
                    data = {}
                data.update(request.path_params)
                if operation == "source":
                    data["ordinal"] = int(data["ordinal"])
                result = await run_in_threadpool(execute, operation, token, data)
                return JSONResponse(result, status_code=202 if operation in ("upload","retry") else 200,
                                    headers={"Cache-Control":"no-store"})
            except Denied as exc:
                return error(exc.status)
            except sqlite3.IntegrityError:
                return error(409)
            except (ValueError, KeyError, TypeError, AttributeError):
                return error(422)
            except Exception as exc:
                return error(409 if getattr(exc, "sqlstate", "") in
                             ("23503","23505","23514","40001","40P01") else 503)
        return endpoint

    for method, path, operation in ROUTES:
        app.add_api_route("/api/v1/" + path, handler(operation), methods=[method], name=operation)
