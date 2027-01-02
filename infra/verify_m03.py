"""Actual PostgreSQL acceptance. Invoke in the isolated backend environment."""
import os
import re
import secrets
import subprocess
import sys

import pg

ROOT = pg.ROOT


def main():
    pg.static()
    name = "p04-m03-" + secrets.token_hex(8)
    password = secrets.token_hex(32)
    token = secrets.token_hex(16)
    cid = pg.docker("run", "--pull=never", "-d", "--rm", "--name", name,
                    "--label", "p04.ledger=m03", "--tmpfs", "/var/lib/postgresql/data",
                    "-p", "127.0.0.1::5432", "-e", "POSTGRES_USER=p04",
                    "-e", "POSTGRES_DB=p04_test", "-e", "POSTGRES_PASSWORD",
                    "-e", "POSTGRES_INITDB_ARGS=--locale=C --encoding=UTF8",
                    pg.IMAGE, env=dict(os.environ, POSTGRES_PASSWORD=password))
    try:
        pg.ready(cid)
        mapping = pg.docker("port", cid, "5432/tcp")
        match = re.fullmatch(r"127\.0\.0\.1:([0-9]+)", mapping)
        pg.require(match is not None, "expected one isolated loopback port")
        port = match.group(1)
        print(f"P04 container={cid[:12]} port={port}")
        # Same M02 checks, starting from a fresh schema, then HTTP integration.
        pg.check_cluster(lambda sql: pg.query(cid, sql))
        pg.query(cid, f"COMMENT ON DATABASE p04_test IS 'p04-m03:{token}';")
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith("PG")}
        env.update(P04_DATABASE_URL=f"postgresql://p04:{password}@127.0.0.1:{port}/p04_test",
                   P04_M03_TEST_TOKEN=token, PYTHONPATH=str(ROOT / "backend"),
                   PYTHONUTF8="1")
        subprocess.run([sys.executable, "-X", "utf8", "-u", "tests/test_m03_postgres.py"],
                       cwd=ROOT, env=env, check=True, timeout=180)
    finally:
        pg.docker("stop", cid)
        print(f"Stopped own temporary container {cid[:12]}")
    print("PASS M03 PostgreSQL acceptance")


if __name__ == "__main__":
    main()
