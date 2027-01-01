"""WSGI adapter. Configure the exact HTTPS origin at composition time."""
import json
import secrets
import sqlite3
from http import HTTPStatus
from http.cookies import SimpleCookie

from app.identity.service import Denied, digest, require


def application(service, origin):
    def dispatch(env, headers):
        require(env.get("HTTP_ORIGIN") == origin)
        require(env.get("CONTENT_TYPE", "").split(";")[0] == "application/json", 422)
        n = int(env.get("CONTENT_LENGTH") or 0)
        require(0 <= n <= 65536, 422)
        body = json.loads(env["wsgi.input"].read(n) or b"{}")
        require(isinstance(body, dict), 422)
        method = env["REQUEST_METHOD"]
        path = env["PATH_INFO"]
        require(path.startswith("/api/v1/"), 404)
        route = path[8:]
        key = method, route
        cookie = "__Host-session="
        flags = "; Path=/; Secure; HttpOnly; SameSite=Strict"
        if key == ("POST", "sessions"):
            result = service.login(**body)
        else:
            jar = SimpleCookie(env.get("HTTP_COOKIE", ""))
            require("__Host-session" in jar, 401)
            token = jar["__Host-session"].value
            require(secrets.compare_digest(env.get("HTTP_X_CSRF_TOKEN", ""), digest("csrf:" + token)))
            routes = {("POST","sessions/switch"): "switch", ("DELETE","sessions/current"): "logout",
                      ("POST","tenants"): "create", ("POST","members"): "member",
                      ("POST","departments"): "department", ("POST","knowledge-bases"): "kb"}
            op = routes.get(key)
            match method, route.split("/"):
                case "PATCH", ["tenants", tenant]:
                    op, body["tenant"] = "configure", tenant
                case "PATCH", ["members", uid]:
                    op, body["uid"] = "member", uid
                case "PUT", ["knowledge-bases", kb, "grants"]:
                    op, body["kb"] = "grants", kb
            require(op, 404)
            result = service.action(token, op, **body)
            if op == "logout":
                headers.append(("Set-Cookie", cookie + flags + "; Max-Age=0"))
        if "token" in result:
            token = result.pop("token")
            headers.append(("Set-Cookie", cookie + token + flags))
            result["csrf"] = digest("csrf:" + token)
        return result

    def app(env, start):
        headers = [("Content-Type", "application/json"), ("Cache-Control", "no-store")]
        try:
            result = dispatch(env, headers)
            code = 200
        except Exception as exc:
            if isinstance(exc, Denied):
                code = exc.status
            elif isinstance(exc, sqlite3.IntegrityError) or getattr(exc, "sqlstate", "") in ("23503","23505","23514"):
                code = 409
            elif isinstance(exc, (KeyError, ValueError, AttributeError, TypeError)):
                code = 422
            else:
                code = 503
            result = dict(code=code, message=HTTPStatus(code).phrase, request_id=secrets.token_hex(12))
        start(f"{code} {HTTPStatus(code).phrase}", headers)
        return [json.dumps(result).encode()]
    return app
