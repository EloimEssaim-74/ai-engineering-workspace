"""Run from backend. Two disposable local PostgreSQL clusters; no existing volume."""
from pathlib import Path
import os
import secrets
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]


def docker(*args, sql=None, env=None):
    return subprocess.run(["docker", *args], input=sql, text=True, check=True,
                          stdout=subprocess.PIPE, env=env, timeout=90).stdout.strip()


def verify(attempt):
    password = secrets.token_hex(24)
    cid = docker("run", "--pull=never", "--rm", "-d", "--label", "project=P02",
                 "--tmpfs", "/var/lib/postgresql/data", "-p", "127.0.0.1::5432",
                 "-e", "POSTGRES_DB=p02_disposable", "-e", "POSTGRES_PASSWORD",
                 "postgres:16", env=dict(os.environ, POSTGRES_PASSWORD=password))
    try:
        for _ in range(60):
            try:
                docker("exec", cid, "pg_isready", "-h", "127.0.0.1", "-U", "postgres",
                       "-d", "p02_disposable")
                break
            except subprocess.CalledProcessError:
                time.sleep(1)
        else:
            raise TimeoutError("PostgreSQL startup failed")
        psql = ["exec", "-i", cid, "psql", "-X", "-v", "ON_ERROR_STOP=1",
                "-U", "postgres", "-d", "p02_disposable"]
        migration = "\n".join((ROOT / "migrations" / name).read_text("utf8")
                              for name in ("001.sql", "002_postgres.sql"))
        print(docker(*psql, "-1", "-f", "-", sql=migration))
        print(docker(*psql, sql=(ROOT / "tests/isolation/rls.sql").read_text("utf8")))
        print("P02 fresh migration and RLS passed", attempt, flush=True)
        port = int(docker("port", cid, "5432/tcp").split(":")[-1])
        dsn = f"postgresql://postgres:{password}@127.0.0.1:{port}/p02_disposable"
        subprocess.run([sys.executable, "-m", "pytest", "-q", "-s", "--tb=short",
                        "tests/isolation/test_identity.py", "-k", "not reopen"],
                       check=True, cwd=ROOT, env=dict(os.environ, P02_TEST_DSN=dsn))
    finally:
        docker("stop", cid)


if __name__ == "__main__":
    for i in (1, 2):
        verify(i)
