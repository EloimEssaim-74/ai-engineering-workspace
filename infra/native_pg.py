"""Disposable PostgreSQL 16 clusters for P04. Never use an existing PGDATA."""
import os
import secrets
import shutil
import socket
import subprocess
import tempfile
from pathlib import Path


def cycle(check):
    binary = shutil.which("pg_ctl")
    if not binary:
        raise RuntimeError("PostgreSQL 16 bin directory required on PATH")
    folder = Path(binary).parent
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("PG")}
    env.update(PGCLIENTENCODING="UTF8", PGPASSWORD=secrets.token_hex(32))

    def run(tool, *args, data=None):
        cmd = [str(folder / (tool + Path(binary).suffix)), *args]
        out = subprocess.run(cmd, env=env, input=data, stdout=subprocess.PIPE,
                             encoding="utf8", check=True).stdout.strip()
        print(out)
        return out

    if "PostgreSQL) 16." not in run("postgres", "--version"):
        raise RuntimeError("Expected PostgreSQL 16")
    with tempfile.TemporaryDirectory(prefix="p04-m02-") as base:
        cluster = str(Path(base) / "cluster")
        pw = Path(base) / 'pw'
        pw.write_text(env['PGPASSWORD'], encoding='ascii')
        run("initdb", "-D", cluster, "--locale=C", "-E", "UTF8", "-U", "p04",
            "--auth=scram-sha-256", f'--pwfile={pw}')
        pw.unlink()
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = str(sock.getsockname()[1])
        env.update(PGHOST="127.0.0.1", PGPORT=port, PGUSER="p04", PGCONNECT_TIMEOUT="5")
        log = str(Path(base) / "server.log")

        def query(sql, db="p04_test"):
            return run("psql", "-XqAtw", "-v", "ON_ERROR_STOP=1", "-d", db, data=sql)

        try:
            run("pg_ctl", "-D", cluster, "-l", log, "-w", "-o",
                f"-h 127.0.0.1 -p {port}", "start")
            query("CREATE DATABASE p04_test;", "postgres")
            return check(query)
        finally:
            if (Path(cluster) / "postmaster.pid").exists():
                run("pg_ctl", "-D", cluster, "-w", "-m", "fast", "stop")
