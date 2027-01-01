import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .errors import PlatformError
from .paths import state_dir


def utcnow():
    return datetime.now(timezone.utc)


def to_iso(dt):
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def parse_iso(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


class LeaseStore:
    """SQLite 租约账本。事务使用 BEGIN IMMEDIATE，协调并发领取。"""

    def __init__(self, db_path=None):
        self.db_path = Path(db_path) if db_path else state_dir() / "platform.sqlite3"
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.db_path), timeout=30.0, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA busy_timeout = 30000")
        try:
            self.conn.execute("PRAGMA journal_mode = WAL")
        except sqlite3.OperationalError:
            pass
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS leases (
                id TEXT PRIMARY KEY,
                kind TEXT NOT NULL,
                project TEXT NOT NULL,
                task TEXT NOT NULL,
                purpose TEXT NOT NULL DEFAULT '',
                resource TEXT NOT NULL,
                amount INTEGER NOT NULL DEFAULT 0,
                owner TEXT NOT NULL,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                released_at TEXT,
                status TEXT NOT NULL DEFAULT 'active',
                metadata TEXT NOT NULL DEFAULT '{}'
            )
            """
        )
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_leases_kind_status ON leases(kind, status)"
        )
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_leases_project ON leases(project)"
        )

    @contextmanager
    def transaction(self):
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            yield self
        except BaseException:
            try:
                self.conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            raise
        else:
            self.conn.execute("COMMIT")

    def _to_dict(self, row, now=None):
        item = dict(row)
        try:
            item["metadata"] = json.loads(item.get("metadata") or "{}")
        except (TypeError, ValueError):
            item["metadata"] = {}
        now = now or utcnow()
        item["expired"] = item["status"] == "active" and now > parse_iso(item["expires_at"])
        return item

    def get(self, lease_id, now=None):
        row = self.conn.execute("SELECT * FROM leases WHERE id = ?", (lease_id,)).fetchone()
        return self._to_dict(row, now=now) if row else None

    def insert_lease(self, record):
        metadata = record.get("metadata", {})
        if not isinstance(metadata, str):
            metadata = json.dumps(metadata, ensure_ascii=False)
        try:
            self.conn.execute(
                """
                INSERT INTO leases (
                    id, kind, project, task, purpose, resource, amount, owner,
                    created_at, expires_at, released_at, status, metadata
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record["id"],
                    record["kind"],
                    record["project"],
                    record["task"],
                    record.get("purpose", ""),
                    str(record["resource"]),
                    int(record.get("amount", 0)),
                    record["owner"],
                    record["created_at"],
                    record["expires_at"],
                    record.get("released_at"),
                    record.get("status", "active"),
                    metadata,
                ),
            )
        except sqlite3.IntegrityError as exc:
            raise PlatformError(f"租约写入冲突：{exc}") from exc
        return self.get(record["id"])

    def list_leases(self, kind=None, active_only=False, project=None, now=None):
        clauses = []
        params = []
        if kind:
            clauses.append("kind = ?")
            params.append(kind)
        if active_only:
            clauses.append("status = 'active'")
        if project:
            clauses.append("project = ?")
            params.append(project)
        sql = "SELECT * FROM leases"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY created_at, id"
        now = now or utcnow()
        rows = self.conn.execute(sql, params).fetchall()
        return [self._to_dict(row, now=now) for row in rows]

    def release(self, lease_id, owner=None, now=None):
        with self.transaction():
            lease = self.get(lease_id)
            if lease is None:
                raise PlatformError(f"租约不存在：{lease_id}")
            if lease["status"] != "active":
                raise PlatformError(f"租约已释放或非活动状态：{lease_id}")
            if owner is not None and lease["owner"] != owner:
                raise PlatformError(
                    f"租约 {lease_id} 属于 {lease['owner']}，不能由 {owner} 释放"
                )
            released_at = to_iso(now or utcnow())
            self.conn.execute(
                "UPDATE leases SET status = 'released', released_at = ? WHERE id = ?",
                (released_at, lease_id),
            )
        return self.get(lease_id)

    def close(self):
        try:
            self.conn.close()
        except sqlite3.Error:
            pass
