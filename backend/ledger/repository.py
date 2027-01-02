"""PostgreSQL transaction boundaries. Every operation owns its connection."""
from dataclasses import dataclass, field
from datetime import timezone
import os
from uuid import uuid4
from .contracts import APIError


@dataclass(frozen=True)
class Settings:
    dsn: str = field(repr=False)

    @classmethod
    def from_env(cls):
        dsn = os.environ.get("P04_DATABASE_URL")
        if not dsn:
            raise RuntimeError("P04_DATABASE_URL must be explicitly configured")
        return cls(dsn)


def connect(settings):
    import psycopg
    from psycopg.rows import dict_row
    return psycopg.connect(settings.dsn, row_factory=dict_row, connect_timeout=5,
                           application_name="p04-ledger")


def project(row):
    return dict(id=str(row["id"]), amount_cents=row["amount_cents"],
                spent_on=row["spent_on"].isoformat(), note=row["note"],
                created_at=row["created_at"].astimezone(timezone.utc).isoformat(
                    timespec="microseconds").replace("+00:00", "Z"))


class Ledger:
    def __init__(self, settings):
        self.settings = settings

    def health(self):
        with connect(self.settings) as conn:
            conn.execute("SELECT id FROM expenses LIMIT 0")
            conn.execute("SELECT id FROM expense_audit LIMIT 0")

    def create(self, expense):
        from psycopg.errors import UniqueViolation
        fingerprint = expense.fingerprint
        try:
            with connect(self.settings) as conn:
                conn.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
                row = conn.execute(
                    """INSERT INTO expenses
                    (id,idempotency_key,payload_sha256,amount_cents,spent_on,note)
                    VALUES (%s,%s,%s,%s,%s,%s) RETURNING *""",
                    (uuid4(), expense.key, fingerprint, expense.amount_cents,
                     expense.spent_on, expense.note)).fetchone()
                conn.execute(
                    """INSERT INTO expense_audit
                    (expense_id,event_type,amount_cents,spent_on,note,idempotency_key,payload_sha256,created_at)
                    VALUES (%s,'expense_created',%s,%s,%s,%s,%s,%s)""",
                    (row["id"], row["amount_cents"], row["spent_on"], row["note"],
                     row["idempotency_key"], row["payload_sha256"], row["created_at"]))
            # Connection context commits before any successful response.
            return 201, project(row)
        except UniqueViolation as exc:
            if exc.diag.constraint_name != "expenses_idempotency_key_unique":
                raise
            # Failed transaction has already rolled back and closed.
            # A fresh connection reads the winning committed row.
            with connect(self.settings) as conn:
                row = conn.execute("SELECT * FROM expenses WHERE idempotency_key=%s",
                                   (expense.key,)).fetchone()
            if row is None:
                raise RuntimeError("unique key winner not visible") from None
            if row["payload_sha256"] != fingerprint:
                raise APIError(409, "IDEMPOTENCY_CONFLICT", "幂等键已用于另一笔不同载荷的支出") from None
            return 200, project(row)

    def list(self, query):
        filters = []
        params = []
        if query.date_from is not None:
            filters.append("spent_on >= %s")
            params.append(query.date_from)
        if query.date_to is not None:
            filters.append("spent_on <= %s")
            params.append(query.date_to)
        where = " WHERE " + " AND ".join(filters) if filters else ""
        with connect(self.settings) as conn:
            # One snapshot for count + page, even if another writer commits.
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            total = conn.execute("SELECT count(*) AS total FROM expenses" + where,
                                 params).fetchone()["total"]
            rows = conn.execute("SELECT * FROM expenses" + where +
                                " ORDER BY spent_on DESC, created_at DESC, id DESC LIMIT %s OFFSET %s",
                                [*params, query.limit, query.offset]).fetchall()
        return {"items": [project(row) for row in rows], "total": total}
