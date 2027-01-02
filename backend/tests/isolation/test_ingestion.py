import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from io import BytesIO
import os
from pathlib import Path
import secrets
from uuid import uuid4

import httpx2
import pytest
from pypdf import PdfWriter
from pypdf.generic import (DictionaryObject, NameObject, DecodedStreamObject,
                           ArrayObject, NumberObject)

from app.api.asgi import create_app
from app.identity.service import Identity, Denied, credential
from app.knowledge.local import connect
from app.knowledge.parsing import parse, MAX_BYTES
from app.knowledge.service import Ingestion, MAX_ATTEMPTS
from app.retrieval.embeddings.bge import BGEEmbedding
from app.retrieval.exceptions import ModelUnavailable
from app.retrieval.retrievers.dense import DenseRetriever
from app.retrieval.schemas import Scope
from app.worker.ingest import tick


def pdf(text="住宿五百元"):
    """Synthetic PDF with CID font and explicit Unicode map; no external data."""
    writer = PdfWriter()
    page = writer.add_blank_page(width=400, height=200)
    if text:
        def obj(**values):
            return DictionaryObject({NameObject("/"+k):v for k,v in values.items()})
        def stream(data):
            st = DecodedStreamObject()
            st.set_data(data)
            return writer._add_object(st)
        cmap = (b"/CIDInit /ProcSet findresource begin 12 dict begin begincmap\n"
                b"/CMapName /Synthetic def /CMapType 2 def\n"
                b"1 begincodespacerange <0000> <FFFF> endcodespacerange\n"
                + str(len(text)).encode() + b" beginbfchar\n"
                + b"\n".join(f"<{i+1:04X}> <{ord(ch):04X}>".encode() for i,ch in enumerate(text))
                + b"\nendbfchar endcmap CMapName currentdict /CMap defineresource pop end end")
        cid = writer._add_object(obj(Type=NameObject("/Font"),Subtype=NameObject("/CIDFontType2"),
                                     BaseFont=NameObject("/Synthetic"), DW=NumberObject(1000)))
        font = writer._add_object(obj(Type=NameObject("/Font"), Subtype=NameObject("/Type0"),
                                      BaseFont=NameObject("/Synthetic"), Encoding=NameObject("/Identity-H"),
                                      DescendantFonts=ArrayObject([cid]), ToUnicode=stream(cmap)))
        page[NameObject("/Resources")] = obj(Font=obj(F1=font))
        content = "BT /F1 12 Tf 20 80 Td <" + "".join(f"{i+1:04X}" for i in range(len(text))) + "> Tj ET"
        page[NameObject("/Contents")] = stream(content.encode())
    else:
        # Actual image-only page (synthetic 1x1 grayscale pixel), no text layer.
        image = DecodedStreamObject()
        image.set_data(b"\x80")
        for key,value in {"Type":NameObject("/XObject"),"Subtype":NameObject("/Image"),
                          "Width":NumberObject(1),"Height":NumberObject(1),
                          "ColorSpace":NameObject("/DeviceGray"),"BitsPerComponent":NumberObject(8)}.items():
            image[NameObject("/"+key)] = value
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/XObject"):DictionaryObject({NameObject("/Im1"):writer._add_object(image)})})
        stream = DecodedStreamObject()
        stream.set_data(b"q 100 0 0 100 0 0 cm /Im1 Do Q")
        page[NameObject("/Contents")] = writer._add_object(stream)
    buf = BytesIO()
    writer.write(buf)
    return buf.getvalue()


class Encoder:
    def encode_documents(self, docs):
        return {k: [1.0]+[0.0]*511 for k in docs}

    def encode_query(self, text):
        return [1.0]+[0.0]*511


class Broken:
    def encode_documents(self, docs):
        raise ModelUnavailable("synthetic failure")


@pytest.fixture
def env(tmp_path):
    dsn = os.getenv("P02_M03_DSN")
    path = tmp_path / "ingest.sqlite"
    if dsn:
        import psycopg
        from app.infra.postgres import connect as app_connect
        app_dsn = os.environ["P02_M03_APP_DSN"]
        from psycopg.conninfo import conninfo_to_dict
        for value in (dsn, app_dsn):
            info = conninfo_to_dict(value)
            assert info["dbname"] == "p02_disposable" and info["host"] in ("127.0.0.1","localhost")
            assert not info.get("hostaddr") or info["hostaddr"] == "127.0.0.1"
        def factory():
            db = app_connect(app_dsn)
            assert db.execute("SELECT current_user,rolsuper,rolbypassrls FROM pg_roles WHERE rolname=current_user").fetchone() == ("p02_runtime",False,False)
            return db
        admin = psycopg.connect(dsn, autocommit=True)
    else:
        def factory():
            return connect(path)
        admin = factory()
    namespace = uuid4().hex[:12]
    tenants = ["A"+namespace, "B"+namespace]
    users = {u:u+namespace for u in ("root","admin","writer","reader")}
    password = secrets.token_urlsafe()
    with closing(admin):
        ident = Identity(admin)
        for u, uid in users.items():
            ident.run("INSERT INTO account VALUES(?,?,?)",uid,credential(password),int(u=="root"))
    with closing(factory()) as db:
        s = Identity(db)
        root = s.login(users["root"],password)["token"]
        tokens = {}
        for t in tenants:
            s.action(root,"create",tenant=t,admin=users["admin"],quota=50)
            a = s.login(users["admin"],password,t)["token"]
            s.action(a,"department",dept="sales")
            s.action(a,"kb",kb="travel")
            for u, role in (("writer","maintainer"),("reader","employee")):
                s.action(a,"member",uid=users[u],active=True,role=role,departments=["sales"])
            s.action(a,"grants",kb="travel",grants={"sales":"write"})
            tokens[t] = (a,s.login(users["writer"],password,t)["token"],
                         s.login(users["reader"],password,t)["token"])
    return factory, tenants, tokens, users, password


def upload(s, token, raw=b"travel 500", filename="policy.txt", key="one", doc=None):
    return s.upload(token,"travel",filename,raw,key,doc)


def test_parse_and_validate():
    assert parse("policy.pdf",pdf())[0].text == "住宿五百元"
    text="住宿五百元\n\n火车票"
    p=parse("policy.md",text.encode())
    assert [(x.paragraph,x.start,x.end,x.text) for x in p] == [(1,0,5,"住宿五百元"),(2,7,10,"火车票")]
    assert parse("policy.txt",text.encode()) == p
    for name, raw, code in [
        ("../x.txt",b"ok",422),("x.exe",b"ok",415),
        ("x.pdf",b"plain",415),("x.txt",pdf(),415),
        ("x.pdf",b"%PDF-broken",422),("x.pdf",pdf(""),422),
        ("x.txt",b"\x00\xff",422),("x.txt",b"x"*(MAX_BYTES+1),413)]:
        with pytest.raises(Denied,match=str(code)):
            parse(name,raw)


@pytest.mark.model
def test_ingest_formats_and_dense(env):
    factory, (a,b), tokens, _, _ = env
    model = BGEEmbedding()
    with closing(factory()) as db:
        s = Ingestion(db)
        for tenant, name, data in [(a,"policy.pdf",pdf()),(a,"rail.md","火车票".encode()),
                                    (b,"policy.txt","住宿八百元".encode())]:
            _, writer, reader = tokens[tenant]
            r = upload(s,writer,data,name,uuid4().hex)
            assert r["state"] == "queued"
            assert tick(s,tenant,model)
            status = s.job(reader,r["job_id"])
            assert status["state"] == "ready" and status["completed_chunks"] == status["total_chunks"] > 0
            s.publish(writer,"travel",r["document_id"],r["version_id"],None)
        for tenant, expected in [(a,"住宿五百元"),(b,"住宿八百元")]:
            idx = s.active_index(tokens[tenant][2],"travel")
            hits = DenseRetriever(model,idx).search("住宿",Scope(tenant,{"travel"}),5)
            assert hits[0].chunk.text == expected
            assert all(h.chunk.tenant == tenant for h in hits)


def test_concurrent_idempotency(env):
    factory,(a,b),tokens,users,pw=env
    writer=tokens[a][1]
    with closing(factory()) as db:
        second=Identity(db).login(users["writer"],pw,a)["token"]
    def submit(i):
        with closing(factory()) as db:
            return upload(Ingestion(db),writer if i%2 else second,key=f"request-{i%3}")
    with ThreadPoolExecutor(max_workers=4) as pool:
        results=list(pool.map(submit,range(8)))
    assert len({r["job_id"] for r in results}) == 1
    assert len({r["version_id"] for r in results}) == 1
    with closing(factory()) as db:
        s=Ingestion(db)
        r=results[0]
        with pytest.raises(Denied,match="409"):
            upload(s,writer,b"other",key="request-0")
        assert tick(s,a,Encoder())
        assert not tick(s,a,Encoder())
        s.publish(writer,"travel",r["document_id"],r["version_id"],None)
        assert len(s.active_index(writer,"travel").rows)==1
        with pytest.raises(Denied,match="404"):
            s.job(tokens[b][1],r["job_id"])
        with pytest.raises(Denied,match="403"):
            upload(s,tokens[a][2],key="bad")


def test_leases_retries(env):
    factory,(a,_),tokens,_,_=env
    with closing(factory()) as db:
        s=Ingestion(db)
        writer=tokens[a][1]
        r=upload(s,writer)
        l1=s.claim(a,now=10,lease_seconds=2)
        assert s.claim(a,now=11) is None
        s.renew(l1,now=11,seconds=1,completed=0,total=1)
        assert s.job(writer,r["job_id"])["total_chunks"]==1
        l2=s.claim(a,now=12,lease_seconds=2)
        assert l1.job==l2.job and l1.token!=l2.token
        with pytest.raises(Denied,match="409"):
            s.finish(l1,parse(l1.filename,l1.raw),list(Encoder().encode_documents({"x":"x"}).values()),now=12)
        s.fail(l2,"invalid",now=13,transient=False)
        assert s.job(writer,r["job_id"])["state"]=="failed"
        assert s.job(writer,r["job_id"],retry=True)["state"]=="queued"
        l3=s.claim(a,now=14,lease_seconds=1)
        assert l3 is not None
        assert s.claim(a,now=15) is None
        assert s.job(writer,r["job_id"])["attempts"]==MAX_ATTEMPTS
        with pytest.raises(Denied,match="409"):
            s.job(writer,r["job_id"],retry=True)


def test_versions_and_revocation(env):
    factory,(a,b),tokens,users,_=env
    admin,w,reader=tokens[a]
    with closing(factory()) as db:
        s=Ingestion(db)
        old=upload(s,w)
        tick(s,a,Encoder())
        doc,v1=old["document_id"],old["version_id"]
        s.publish(w,"travel",doc,v1,None)
        new=upload(s,w,b"travel 800",key="two",doc=doc)
        v2=new["version_id"]
        with pytest.raises(Denied,match="409"):
            s.publish(w,"travel",doc,v2,v1)
        for _ in range(3):
            assert tick(s,a,Broken())
        assert s.job(w,new["job_id"])["state"] == "failed"
        assert next(iter(s.active_index(reader,"travel").rows.values()))[0].text=="travel 500"
        third=upload(s,w,b"travel 900",key="three",doc=doc)
        tick(s,a,Encoder())
        v3=third["version_id"]
        with s.transaction():
            s.bind(a)
            s.run("UPDATE document_chunk SET vector_json=? WHERE tenant_id=? AND version_id=?", "[]", a,v3)
        with pytest.raises(Denied,match="409"):
            s.publish(w,"travel",doc,v3,v1)
        with s.transaction():
            s.bind(a)
            import json
            s.run("UPDATE document_chunk SET vector_json=? WHERE tenant_id=? AND version_id=?",json.dumps([1.0]+[0.0]*511),a,v3)
        s.publish(w,"travel",doc,v3,v1)
        assert s.source(reader,"travel",v1,0)["text"] == "travel 500"
        assert s.source(reader,"travel",v3,0)["filename"] == "policy.txt"
        with pytest.raises(Denied,match="404"):
            s.source(tokens[b][2],"travel",v1,0)
        assert next(iter(s.active_index(reader,"travel").rows.values()))[0].text=="travel 900"
        s.publish(w,"travel",doc,v1,v3)
        with pytest.raises(Denied,match="409"):
            s.publish(w,"travel",doc,v3,v3)
        s.publish(w,"travel",doc,v1,v1,archive=True)
        assert not s.active_index(reader,"travel").rows
        s.publish(w,"travel",doc,v1,None)
        assert next(iter(s.active_index(reader,"travel").rows.values()))[0].text=="travel 500"
        queued=upload(s,w,b"travel 1000",key="four",doc=doc)
        lease=s.claim(a)
        s.action(admin,"grants",kb="travel",grants={})
        for op in (lambda:s.job(w,queued["job_id"]),lambda:s.publish(w,"travel",doc,v3,v1),
                   lambda:s.active_index(reader,"travel"),lambda:s.renew(lease),lambda:s.source(reader,"travel",v1,0)):
            with pytest.raises(Denied,match="404"):
                op()
        s.fail(lease,"access_revoked",transient=False)
        s.action(admin,"grants",kb="travel",grants={"sales":"write"})
        assert s.job(w,queued["job_id"])["state"]=="failed"


def test_http_ingestion(env):
    factory,(a,b),tokens,users,pw=env
    origin="https://p02.test"
    app=create_app(factory,origin)
    async def run():
        async with httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app),base_url=origin+"/api/v1/",headers={"Origin":origin}) as c:
            login=await c.post("sessions",json=dict(uid=users["writer"],password=pw,tenant=a))
            assert login.status_code==200
            c.headers["x-csrf-token"]=login.json()["csrf"]
            headers={"content-type":"application/octet-stream","idempotency-key":"r"}
            url="knowledge-bases/travel/documents?filename=policy.txt"
            r=await c.post(url,content=b"travel 500",headers=headers)
            assert r.status_code==202,r.text
            data=r.json()
            job,doc,v=data["job_id"],data["document_id"],data["version_id"]
            assert (await c.get("jobs/"+job)).json()["state"]=="queued"
            assert (await c.post("jobs/"+job+"/retry")).status_code==409
            with closing(factory()) as db:
                service=Ingestion(db)
                lease=service.claim(a)
                service.fail(lease,"synthetic",transient=False)
            response=await c.post("jobs/"+job+"/retry")
            assert response.status_code==202 and response.json()["state"]=="queued"
            with closing(factory()) as db:
                tick(Ingestion(db),a,Encoder())
            payload=dict(kb="travel",version=v,expected=None)
            assert (await c.post(f"documents/{doc}/publish",json=payload)).status_code==200
            assert (await c.get(f"knowledge-bases/travel/versions/{v}/chunks/0")).json()["text"]=="travel 500"
            payload["expected"]=v
            assert (await c.post(f"documents/{doc}/archive",json=payload)).status_code==200
            assert (await c.post(url,content=b"other",headers=headers)).status_code==409
            assert (await c.post(url,content=b"x"*(MAX_BYTES+1),headers=headers)).status_code==413
            assert (await c.post("knowledge-bases/travel/documents?filename=evil.pdf",content=b"not pdf",
                                 headers={**headers,"idempotency-key":"bad"})).status_code==415
            switch=await c.post("sessions/switch",json={"tenant":b})
            assert switch.status_code==200
            assert (await c.get("jobs/"+job)).status_code==404
            assert (await c.get(f"knowledge-bases/travel/versions/{v}/chunks/0")).status_code==404
    asyncio.run(run())


def test_atomic_recovery(env):
    """A worker disconnects after a failed chunk transaction; new lease can finish."""
    from dataclasses import replace
    import sqlite3
    factory,(a,_),tokens,_,_=env
    writer=tokens[a][1]
    with closing(factory()) as db:
        s=Ingestion(db)
        r=upload(s,writer,b"travel 500\n\nrail")
        lease=s.claim(a,now=100,lease_seconds=1)
        pieces=parse(lease.filename,lease.raw)
        bad=[pieces[0],replace(pieces[1],end=pieces[1].start)]
        if s.pg:
            from psycopg import IntegrityError
        else:
            IntegrityError=sqlite3.IntegrityError
        with pytest.raises(IntegrityError):
            s.finish(lease,bad,[[1.0]+[0.0]*511]*2,now=100)
        with s.transaction():
            s.bind(a)
            assert s.run("SELECT count(*) FROM document_chunk WHERE tenant_id=? AND version_id=?",
                         a,r["version_id"]).fetchone()[0]==0
    with closing(factory()) as db:
        s=Ingestion(db)
        new=s.claim(a,now=101,lease_seconds=5)
        assert new.token!=lease.token
        s.finish(new,pieces,[[1.0]+[0.0]*511]*2,now=102)
        assert s.job(writer,r["job_id"])["completed_chunks"]==2
        s.publish(writer,"travel",r["document_id"],r["version_id"],None)
        assert len(s.active_index(writer,"travel").rows)==2
