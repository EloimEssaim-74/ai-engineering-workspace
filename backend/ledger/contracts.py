"""M01 wire contract; no database dependency."""
from dataclasses import dataclass
from datetime import date, datetime
import hashlib
import json
import re
from zoneinfo import ZoneInfo


class APIError(Exception):
    def __init__(self, status, code, message, fields=None):
        super().__init__(code)
        self.status = status
        self.body = {"error": {"code": code, "message": message, "fields": fields or {}}}


def invalid(fields):
    return APIError(422, "VALIDATION_ERROR", "请求参数不合法", fields)


def today():
    return datetime.now(ZoneInfo("Asia/Shanghai")).date()


def parse_date(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("date format")
    return date.fromisoformat(value)


def parse_json(media_type, raw):
    parts = [part.strip().lower() for part in (media_type or "").split(";")]
    if parts[0] != "application/json" or (len(parts) > 1 and
            (len(parts) != 2 or not re.fullmatch(r'charset\s*=\s*(?:utf-8|"utf-8")', parts[1]))):
        raise APIError(415, "UNSUPPORTED_MEDIA_TYPE", "需要 application/json")
    def reject_constant(value):
        raise ValueError(value)
    # Very large integer tokens are syntactically valid JSON but cannot be
    # legal amounts. Avoid Python's integer digit limit changing 422 to 400.
    def int_token(value):
        return int(value) if len(value.lstrip("-")) <= 10 else object()
    try:
        value = json.loads(raw.decode("utf8"), parse_constant=reject_constant, parse_int=int_token)
    except (ValueError, UnicodeError, RecursionError):
        raise APIError(400, "INVALID_JSON", "请求体不是合法 JSON") from None
    if not isinstance(value, dict):
        raise APIError(400, "INVALID_JSON", "请求体必须是 JSON 对象")
    return value


@dataclass(frozen=True)
class ExpenseInput:
    key: str
    amount_cents: int
    spent_on: date
    note: str | None

    @property
    def fingerprint(self):
        payload = {"amount_cents": self.amount_cents, "spent_on": self.spent_on.isoformat(), "note": self.note}
        return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True,
                                         separators=(",", ":")).encode("utf8")).hexdigest()


def validate_expense(key, body, business_today):
    errors = {}
    if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9._:-]{1,64}", key):
        errors["Idempotency-Key"] = "必须为 1–64 个允许的 ASCII 字符"
    for field in body.keys() - {"amount_cents", "spent_on", "note"}:
        # Invalid Unicode field names cannot be echoed as UTF-8 JSON.
        errors[field.encode("utf8", "backslashreplace").decode("utf8")] = "未知字段"
    amount = body.get("amount_cents")
    if type(amount) is not int or not 1 <= amount <= 100000000:
        errors["amount_cents"] = "必须为 1 到 100000000 之间的整数（单位：分）"
    spent_on = None
    try:
        spent_on = parse_date(body.get("spent_on"))
    except ValueError:
        errors["spent_on"] = "必须是有效 YYYY-MM-DD 日期"
    note = body.get("note")
    if note is not None:
        if not isinstance(note, str):
            errors["note"] = "必须为字符串或 null"
        else:
            note = note.strip() or None
            if note is not None and (len(note) > 200 or "\x00" in note or
                                     any(0xD800 <= ord(c) <= 0xDFFF for c in note)):
                errors["note"] = "备注长度或字符非法"
    if spent_on is not None and spent_on > business_today:
        errors["spent_on"] = "必须是今天及以前的 YYYY-MM-DD 日期（Asia/Shanghai）"
    if errors:
        raise invalid(errors)
    return ExpenseInput(key, amount, spent_on, note)


@dataclass(frozen=True)
class ExpenseQuery:
    date_from: date | None
    date_to: date | None
    limit: int
    offset: int


def validate_query(params):
    errors, values = {}, {}
    for key in ("date_from", "date_to", "limit", "offset"):
        entries = params.getlist(key)
        if len(entries) > 1 or any(name.startswith(key + "[") for name in params):
            errors[key] = "只接受单个值"
            continue
        if not entries:
            values[key] = {"limit": 20, "offset": 0}.get(key)
            continue
        value = entries[0]
        try:
            if key.startswith("date_"):
                values[key] = parse_date(value)
            else:
                if not re.fullmatch(r"[0-9]+", value):
                    raise ValueError()
                digits = value.lstrip("0") or "0"
                if len(digits) > 10:
                    raise ValueError()
                number = int(digits)
                low, high = (1, 100) if key == "limit" else (0, 2147483647)
                if not low <= number <= high:
                    raise ValueError()
                values[key] = number
        except ValueError:
            errors[key] = "参数格式或范围非法"
    if values.get("date_from") and values.get("date_to") and values["date_from"] > values["date_to"]:
        errors["date_from"] = "不得晚于 date_to"
    if errors:
        raise invalid(errors)
    return ExpenseQuery(**values)
