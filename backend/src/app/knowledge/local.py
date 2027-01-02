"""Disposable SQLite analogue for local application tests only."""
from pathlib import Path
from app.identity.service import local


def connect(path):
    db = local(path)
    if db.execute("pragma user_version").fetchone()[0] == 1:
        sql = Path(__file__).resolve().parents[3] / "migrations/003_ingestion.sql"
        db.executescript("BEGIN;" + sql.read_text("utf8") + "PRAGMA user_version=2;COMMIT;")
    return db
