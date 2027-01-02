import asyncio
import secrets
import httpx2
from app.api.asgi import create_app
from app.identity.service import local, credential


def test_fastapi(tmp_path):
    path = tmp_path / "contract.sqlite"
    pw = secrets.token_urlsafe()
    db = local(path)
    for uid in ("root", "admin", "employee"):
        db.execute("INSERT INTO account VALUES(?,?,?)", (uid, credential(pw), int(uid == "root")))
    db.close()
    origin = "https://p02.test"
    app = create_app(lambda: local(path), origin)

    async def scenario():
        async with httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app),
                                      base_url=origin + "/api/v1/",
                                      headers={"Origin": origin}) as c:
            async def call(method, route, code=200, **data):
                r = await c.request(method, route, json=data)
                assert r.status_code == code, (route, r.text)
                out = r.json()
                if code >= 400:
                    assert out["code"] == code and out["request_id"] and pw not in r.text
                if "csrf" in out:
                    assert "token" not in out
                    cookie = r.headers["set-cookie"].lower()
                    assert all(x in cookie for x in ["secure","httponly","samesite=strict"])
                    c.headers["x-csrf-token"] = out["csrf"]
                return out

            await call("POST","tenants",401)
            await call("POST","sessions",401,uid="root",password=pw+"!")
            await call("POST","sessions",uid="root",password=pw)
            await call("POST","tenants",422,tenant="A",admin="admin",quota=-1)
            for t in "AB":
                await call("POST","tenants",tenant=t,admin="admin",quota=2)
            await call("POST","tenants",409,tenant="A",admin="admin",quota=2)
            await call("PATCH","tenants/B",active=True,quota=3)
            await call("POST","sessions",uid="admin",password=pw,tenant="A")
            await call("POST","departments",dept="sales")
            await call("POST","knowledge-bases",kb="travel")
            await call("PUT","knowledge-bases/travel/grants",grants={"sales":"read"})
            await call("POST","members",uid="employee",active=True,role="employee",departments=["sales"])
            await call("PATCH","members/employee",active=False,role="employee")
            await call("POST","sessions",403,uid="employee",password=pw,tenant="A")
            assert (await call("POST","sessions/switch",tenant="B"))["tenant"] == "B"
            await call("PUT","knowledge-bases/travel/grants",404,grants={})
            c.headers["x-csrf-token"] = "bad"
            await call("DELETE","sessions/current",403)
            await call("POST","sessions",uid="admin",password=pw,tenant="B")
            await call("DELETE","sessions/current")
            await call("DELETE","sessions/current",401)
            await call("GET","sessions",405)
            c.headers["origin"] = "https://other.test"
            await call("POST","sessions",403)
    asyncio.run(scenario())
