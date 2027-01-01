#!/usr/bin/env python3
"""M01 契约样例自洽校验器（仅标准库）。

校验每份 examples/*.json 是否与 docs/api.md 的规则、docs/schema.md 的表与命名约束一致。
不启动服务、不连接数据库、不执行 DDL：样例的 contract_status 均为 not_executed，
本脚本通过只说明“契约与样例自洽”，不代表接口、迁移或并发行为已实测。
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent

EXPECTED_CLOCK = {
    "now_utc": "2027-01-01T12:00:00Z",
    "business_timezone": "Asia/Shanghai",
    "business_today": "2027-01-01",
}
TODAY = date(2027, 1, 1)

API_FIELDS = ("id", "amount_cents", "spent_on", "note", "created_at")
STORED_FIELDS = ("id", "idempotency_key", "payload_sha256", "amount_cents", "spent_on", "note", "created_at")
AUDIT_FIELDS = ("id", "expense_id", "event_type", "amount_cents", "spent_on", "note", "idempotency_key", "payload_sha256", "created_at")
BODY_FIELDS = ("amount_cents", "spent_on", "note")

KEY_RE = re.compile(r"^[A-Za-z0-9._:-]{1,64}$")
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
CREATED_AT_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}Z$")


def canonical_bytes(payload: dict) -> bytes:
    """api.md 3.2：Python json.dumps(ensure_ascii=False, sort_keys=True, separators=(",", ":")) 的 UTF-8 字节。"""
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def sha256_hex(payload: dict) -> str:
    return hashlib.sha256(canonical_bytes(payload)).hexdigest()


def project(row: dict) -> dict:
    return {name: row[name] for name in API_FIELDS}


def normalize_note(value):
    """按 api.md 3.1 规范化 note；返回 (规范化值 或 None, 错误说明 或 None)。"""
    if value is None:
        return None, None
    if type(value) is not str:
        return None, "note 必须为 string 或 null"
    if "\x00" in value:
        return None, "note 不得包含 U+0000"
    text = value.strip()
    if text == "":
        return None, None
    if len(text) > 200:
        return None, "note 去首尾空白后超过 200 字符"
    return text, None


def parse_day(value):
    if type(value) is not str or not DATE_RE.fullmatch(value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def parse_created_at(value):
    if type(value) is not str or not CREATED_AT_RE.fullmatch(value):
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def content_type_ok(value) -> bool:
    if type(value) is not str:
        return False
    parts = [part.strip() for part in value.split(";")]
    if parts[0].lower() != "application/json":
        return False
    for param in parts[1:]:
        if param.lower().replace(" ", "") != "charset=utf-8":
            return False
    return True


def validate_post(headers: dict, body):
    """按 api.md 5.2 顺序推导：媒体类型(415) → JSON 对象(400) → 键与字段(422)。

    返回 (status 或 None, 非法字段集合, 规范载荷 或 None)。
    """
    if not content_type_ok(headers.get("Content-Type")):
        return 415, set(), None
    if type(body) is not dict:
        return 400, set(), None
    fields = set()
    key = headers.get("Idempotency-Key")
    if key is None:
        fields.add("Idempotency-Key")
    elif type(key) is not str or not KEY_RE.fullmatch(key):
        fields.add("Idempotency-Key")
    for name in body:
        if name not in BODY_FIELDS:
            fields.add(name)
    amount = body.get("amount_cents")
    if type(amount) is not int or not (1 <= amount <= 100_000_000):
        fields.add("amount_cents")
    day = parse_day(body.get("spent_on"))
    if day is None or day > TODAY:
        fields.add("spent_on")
    note, note_error = normalize_note(body.get("note"))
    if note_error is not None:
        fields.add("note")
    if fields:
        return 422, fields, None
    payload = {"amount_cents": amount, "spent_on": body["spent_on"], "note": note}
    return None, set(), payload


def validate_query(query: dict):
    """按 api.md 6.1 推导查询参数错误与解析值；未知参数忽略。"""
    errors = {}
    parsed = {"date_from": None, "date_to": None, "limit": 20, "offset": 0}
    for name in ("date_from", "date_to"):
        if name in query:
            day = parse_day(query[name])
            if day is None:
                errors[name] = "必须是有效的 YYYY-MM-DD 日期"
            else:
                parsed[name] = day
    for name, lo, hi in (("limit", 1, 100), ("offset", 0, 2147483647)):
        if name in query:
            value = query[name]
            if type(value) is not str or not re.fullmatch(r"[0-9]+", value):
                errors[name] = "必须为十进制整数字符串"
            else:
                number = int(value)
                if not lo <= number <= hi:
                    errors[name] = f"必须在 {lo}..{hi} 之间"
                else:
                    parsed[name] = number
    if parsed["date_from"] is not None and parsed["date_to"] is not None and parsed["date_from"] > parsed["date_to"]:
        errors["date_from"] = "date_from 不能晚于 date_to"
    return errors, parsed


def check_snapshot(obj: dict, errors: list, prefix: str) -> None:
    """校验支出/审计共有的快照字段规则与 payload_sha256 一致性。"""
    start = len(errors)
    amount = obj.get("amount_cents")
    if type(amount) is not int or not (1 <= amount <= 100_000_000):
        errors.append(f"{prefix}: amount_cents 必须为 1..100000000 的整数")
    day = parse_day(obj.get("spent_on"))
    if day is None or day > TODAY:
        errors.append(f"{prefix}: spent_on 必须是 <= {TODAY} 的有效 YYYY-MM-DD 日期")
    note = obj.get("note")
    if note is not None:
        if type(note) is not str or note == "" or note != note.strip() or len(note) > 200 or "\x00" in note:
            errors.append(f"{prefix}: note 应为 null 或已规范化的 1..200 字符")
    key = obj.get("idempotency_key")
    if type(key) is not str or not KEY_RE.fullmatch(key):
        errors.append(f"{prefix}: idempotency_key 非法（1..64，A-Za-z0-9._:-）")
    digest = obj.get("payload_sha256")
    if type(digest) is not str or not HEX64_RE.fullmatch(digest):
        errors.append(f"{prefix}: payload_sha256 必须为 64 位小写十六进制")
    if parse_created_at(obj.get("created_at")) is None:
        errors.append(f"{prefix}: created_at 必须为固定 UTC 格式 YYYY-MM-DDTHH:MM:SS.ffffffZ")
    if len(errors) == start:
        payload = {"amount_cents": amount, "spent_on": obj["spent_on"], "note": note}
        expected = sha256_hex(payload)
        if digest != expected:
            errors.append(f"{prefix}: payload_sha256 与行内字段指纹不一致（应为 {expected}）")


def check_expense_row(row: dict, errors: list, prefix: str) -> None:
    if type(row) is not dict:
        errors.append(f"{prefix}: 不是对象")
        return
    if set(row) != set(STORED_FIELDS):
        errors.append(f"{prefix}: 字段集合应为 {sorted(STORED_FIELDS)}，实际 {sorted(row)}")
        return
    if type(row["id"]) is not str or not UUID_RE.fullmatch(row["id"]):
        errors.append(f"{prefix}: id 必须为小写 36 字符 UUID")
    check_snapshot(row, errors, prefix)


def check_audit_row(row: dict, errors: list, prefix: str) -> None:
    if type(row) is not dict:
        errors.append(f"{prefix}: 不是对象")
        return
    if set(row) != set(AUDIT_FIELDS):
        errors.append(f"{prefix}: 字段集合应为 {sorted(AUDIT_FIELDS)}，实际 {sorted(row)}")
        return
    if type(row["id"]) is not int or isinstance(row["id"], bool) or row["id"] <= 0:
        errors.append(f"{prefix}: id 必须为正整数")
    if type(row["expense_id"]) is not str or not UUID_RE.fullmatch(row["expense_id"]):
        errors.append(f"{prefix}: expense_id 必须为小写 36 字符 UUID")
    if row["event_type"] != "expense_created":
        errors.append(f"{prefix}: event_type 必须为 expense_created")
    check_snapshot(row, errors, prefix)


def check_prior_state(example: dict, errors: list):
    prior = example.get("prior_state", {})
    if type(prior) is not dict:
        errors.append("prior_state 必须为对象")
        return [], []
    expenses = prior.get("expenses", [])
    audit = prior.get("expense_audit", [])
    audit_present = "expense_audit" in prior
    if type(expenses) is not list or type(audit) is not list:
        errors.append("prior_state.expenses / expense_audit 必须为数组")
        return [], []
    seen_ids, seen_keys = set(), set()
    for index, row in enumerate(expenses):
        prefix = f"prior_state.expenses[{index}]"
        check_expense_row(row, errors, prefix)
        if not isinstance(row, dict):
            continue
        if row.get("id") in seen_ids:
            errors.append(f"{prefix}: id 重复")
        if row.get("idempotency_key") in seen_keys:
            errors.append(f"{prefix}: idempotency_key 重复")
        seen_ids.add(row.get("id"))
        seen_keys.add(row.get("idempotency_key"))
    by_id = {row.get("id"): row for row in expenses if isinstance(row, dict)}
    audit_by_expense = {}
    for index, row in enumerate(audit):
        prefix = f"prior_state.expense_audit[{index}]"
        check_audit_row(row, errors, prefix)
        if not isinstance(row, dict):
            continue
        expense = by_id.get(row.get("expense_id"))
        if expense is None:
            errors.append(f"{prefix}: 孤立审计行（无对应支出 {row.get('expense_id')}）")
            continue
        for field in ("amount_cents", "spent_on", "note", "idempotency_key", "payload_sha256", "created_at"):
            if row.get(field) != expense.get(field):
                errors.append(f"{prefix}: 快照字段 {field} 与对应支出不一致")
        audit_by_expense.setdefault(row.get("expense_id"), []).append(row)
    if audit_present:
        for expense in expenses:
            if not isinstance(expense, dict):
                continue
            rows = audit_by_expense.get(expense.get("id"), [])
            if len(rows) != 1 or rows[0].get("event_type") != "expense_created":
                errors.append(f"prior_state: 支出 {expense.get('id')} 应恰有 1 条 expense_created 审计行")
    return expenses, audit


def validate_example(example: dict, file_stem: str):
    errors = []
    if type(example) is not dict:
        return ["顶层不是 JSON 对象"]
    if example.get("id") != file_stem:
        errors.append(f"id 应为文件名 {file_stem!r}")
    if example.get("contract_status") != "not_executed":
        errors.append("contract_status 必须为 not_executed（尚无服务/数据库实测）")
    if example.get("clock") != EXPECTED_CLOCK:
        errors.append(f"clock 必须等于固定时钟 {EXPECTED_CLOCK}")
    request = example.get("request")
    expected = example.get("expected")
    if type(request) is not dict or type(expected) is not dict:
        errors.append("缺少 request 或 expected 对象")
        return errors
    expenses, audit = check_prior_state(example, errors)
    method = request.get("method")
    status = expected.get("status")

    if method == "POST":
        if request.get("path") != "/expenses":
            errors.append("POST 路径应为 /expenses")
        headers = request.get("headers", {})
        if type(headers) is not dict:
            errors.append("request.headers 必须为对象")
            return errors
        derived_status, derived_fields, payload = validate_post(headers, request.get("body"))
        if derived_status in (400, 415, 422):
            code_map = {400: "INVALID_JSON", 415: "UNSUPPORTED_MEDIA_TYPE", 422: "VALIDATION_ERROR"}
            if status != derived_status:
                errors.append(f"按契约推导状态 {derived_status}，与 expected.status={status} 不符")
            error = expected.get("error")
            if type(error) is not dict:
                errors.append("错误样例应有 expected.error 对象")
            else:
                if error.get("code") != code_map[derived_status]:
                    errors.append(f"error.code 应为 {code_map[derived_status]}，实际 {error.get('code')}")
                if type(error.get("message")) is not str or not error.get("message"):
                    errors.append("error.message 必须为非空字符串（文案不稳定，仅示例）")
                exp_fields = error.get("fields")
                if type(exp_fields) is not dict:
                    errors.append("error.fields 必须为对象（无字段归属时为 {}）")
                else:
                    if set(exp_fields) != derived_fields:
                        errors.append(f"error.fields 键应等于推导出的非法字段 {sorted(derived_fields)}，实际 {sorted(exp_fields)}")
                    for value in exp_fields.values():
                        if type(value) is not str or not value:
                            errors.append("error.fields 的值应为非空说明")
            if expected.get("db_delta") != {"expenses": 0, "expense_audit": 0}:
                errors.append("校验失败样例 db_delta 必须为零")
            if expected.get("idempotency_key_state") != "unbound":
                errors.append("校验失败样例应声明 idempotency_key_state=unbound（失败不绑定键）")
            return errors
        if derived_status is not None:
            errors.append(f"样例期望 {status}，但按契约推导请求应失败为 {derived_status}（fields={sorted(derived_fields)}）")
            return errors
        exp_payload = expected.get("canonical_payload")
        if exp_payload is not None and exp_payload != payload:
            errors.append(f"canonical_payload 应为 {payload}，实际 {exp_payload}")
        digest = sha256_hex(payload)
        if expected.get("payload_sha256") != digest:
            errors.append(f"payload_sha256 应为 {digest}，实际 {expected.get('payload_sha256')}")
        key = headers.get("Idempotency-Key")
        body = expected.get("body")
        if status == 201:
            if type(body) is not dict or set(body) != set(API_FIELDS):
                errors.append(f"201 响应 body 字段应为 {list(API_FIELDS)}")
            else:
                if (body.get("amount_cents"), body.get("spent_on"), body.get("note")) != (
                    payload["amount_cents"], payload["spent_on"], payload["note"]
                ):
                    errors.append("201 响应金额/日期/备注应与规范化载荷一致")
                if type(body.get("id")) is not str or body["id"] != "$EXPENSE_ID":
                    errors.append("201 响应 id 应为占位符 $EXPENSE_ID")
                if body.get("created_at") != "$CREATED_AT":
                    errors.append("201 响应 created_at 应为占位符 $CREATED_AT")
            if expected.get("db_delta") != {"expenses": 1, "expense_audit": 1}:
                errors.append("首次创建 db_delta 应为 expenses+1、expense_audit+1")
            ae = expected.get("audit_event")
            ae_keys = {"event_type", "expense_id", "amount_cents", "spent_on", "note", "idempotency_key", "payload_sha256", "created_at"}
            if type(ae) is not dict or set(ae) != ae_keys:
                errors.append(f"audit_event 字段应为 {sorted(ae_keys)}")
            else:
                if ae.get("event_type") != "expense_created":
                    errors.append("audit_event.event_type 应为 expense_created")
                if ae.get("expense_id") != "$EXPENSE_ID":
                    errors.append("audit_event.expense_id 应为 $EXPENSE_ID（与响应 id 同值）")
                if (ae.get("amount_cents"), ae.get("spent_on"), ae.get("note")) != (
                    payload["amount_cents"], payload["spent_on"], payload["note"]
                ):
                    errors.append("audit_event 快照金额/日期/备注应与规范化载荷一致")
                if ae.get("idempotency_key") != key:
                    errors.append("audit_event.idempotency_key 应与请求头一致")
                if ae.get("payload_sha256") != digest:
                    errors.append("audit_event.payload_sha256 应与本次指纹一致")
                if ae.get("created_at") != "$CREATED_AT":
                    errors.append("audit_event.created_at 应为 $CREATED_AT（与响应 created_at 同值）")
                if type(body) is dict:
                    if body.get("id") != ae.get("expense_id") or body.get("created_at") != ae.get("created_at"):
                        errors.append("响应 id/created_at 应与审计快照一致")
        elif status in (200, 409):
            matches = [row for row in expenses if isinstance(row, dict) and row.get("idempotency_key") == key]
            if len(matches) != 1:
                errors.append(f"幂等键 {key!r} 的已有支出应恰有 1 条，实际 {len(matches)}")
            else:
                prior = matches[0]
                prior_payload = {"amount_cents": prior["amount_cents"], "spent_on": prior["spent_on"], "note": prior["note"]}
                prior_digest = sha256_hex(prior_payload)
                prior_audit = [row for row in audit if isinstance(row, dict) and row.get("expense_id") == prior["id"]]
                if len(prior_audit) != 1 or prior_audit[0].get("event_type") != "expense_created":
                    errors.append("已有支出在 prior_state.expense_audit 中应恰有 1 条 expense_created 记录")
                if status == 200:
                    if prior_digest != digest:
                        errors.append("200 重放样例的载荷指纹必须与已绑定原支出相同")
                    if expected.get("replayed_expense_id") != prior["id"]:
                        errors.append("replayed_expense_id 应等于原支出 id")
                    if body != project(prior):
                        errors.append(f"200 响应体必须等于原支出投影 {project(prior)}，实际 {body}")
                    if expected.get("db_delta") != {"expenses": 0, "expense_audit": 0}:
                        errors.append("重放 db_delta 必须为零")
                else:
                    if prior_digest == digest:
                        errors.append("409 冲突样例的载荷指纹必须与已绑定原支出不同")
                    error = expected.get("error")
                    if type(error) is not dict or error.get("code") != "IDEMPOTENCY_CONFLICT" or error.get("fields") != {}:
                        errors.append("409 错误体应为 code=IDEMPOTENCY_CONFLICT、fields={}")
                    if expected.get("db_delta") != {"expenses": 0, "expense_audit": 0}:
                        errors.append("冲突 db_delta 必须为零（原记录不变）")
                    if expected.get("original_unchanged") is not True:
                        errors.append("冲突样例应声明 original_unchanged=true")
        else:
            errors.append(f"POST 样例 expected.status 不支持：{status}")

    elif method == "GET":
        if request.get("path") != "/expenses":
            errors.append("GET 路径应为 /expenses")
        query = request.get("query", {})
        if type(query) is not dict:
            errors.append("request.query 必须为对象")
            return errors
        q_errors, parsed = validate_query(query)
        if q_errors:
            if status != 422:
                errors.append(f"查询参数非法应返回 422，样例给的是 {status}")
            error = expected.get("error")
            if type(error) is not dict or error.get("code") != "VALIDATION_ERROR":
                errors.append("查询参数非法的 error.code 应为 VALIDATION_ERROR")
            elif type(error.get("fields")) is not dict or set(error.get("fields")) != set(q_errors):
                errors.append(f"查询错误 fields 键应为 {sorted(q_errors)}，实际 {sorted((error.get('fields') or {}).keys())}")
            if expected.get("db_delta") != {"expenses": 0, "expense_audit": 0}:
                errors.append("查询失败样例 db_delta 必须为零")
            return errors
        if status != 200:
            errors.append(f"合法查询应返回 200，样例给的是 {status}")
            return errors
        rows = []
        for row in expenses:
            if not isinstance(row, dict):
                continue
            day = parse_day(row.get("spent_on"))
            if day is None:
                continue
            if parsed["date_from"] is not None and day < parsed["date_from"]:
                continue
            if parsed["date_to"] is not None and day > parsed["date_to"]:
                continue
            rows.append(row)
        rows.sort(
            key=lambda item: (parse_day(item["spent_on"]), parse_created_at(item["created_at"]), item["id"]),
            reverse=True,
        )
        total = len(rows)
        start = parsed["offset"]
        end = start + parsed["limit"]
        want = {"items": [project(row) for row in rows[start:end]], "total": total}
        if expected.get("body") != want:
            errors.append(f"列表响应应为 items={len(want['items'])} 条、total={total}，实际 {expected.get('body')}")
        if expected.get("db_delta") != {"expenses": 0, "expense_audit": 0}:
            errors.append("查询样例 db_delta 必须为零")
    else:
        errors.append(f"不支持的 method：{method}")
    return errors


def check_schema_mapping():
    errors = []
    schema = (REPO / "docs" / "schema.md").read_text(encoding="utf-8")
    blocks = re.findall(r"```sql\n(.*?)```", schema, re.S)
    tables = {}
    for block in blocks:
        match = re.search(r"CREATE TABLE\s+(\w+)\s*\((.*?)\n\);", block, re.S)
        if match:
            tables[match.group(1)] = match.group(2)
    if set(tables) != {"expenses", "expense_audit"}:
        errors.append(f"schema.md 的 DDL 应只含 expenses 与 expense_audit，实际 {sorted(tables)}")
    mapping = json.loads((HERE / "field_mapping.json").read_text(encoding="utf-8"))
    api_fields = mapping.get("api_fields", {})
    required = {"id", "Idempotency-Key", "payload_sha256", "amount_cents", "spent_on", "note", "created_at", "event_type", "expense_audit_id"}
    if set(api_fields) != required:
        errors.append(f"field_mapping.api_fields 键应为 {sorted(required)}，实际 {sorted(api_fields)}")
    mapped_constraints = set()
    for api_field, spec in api_fields.items():
        columns = spec.get("columns", [])
        if not columns:
            errors.append(f"field_mapping.{api_field}: 没有任何映射列")
        for column_spec in columns:
            table = column_spec.get("table")
            column = column_spec.get("column")
            ddl = tables.get(table)
            if ddl is None:
                errors.append(f"field_mapping.{api_field}: 表 {table!r} 不在 schema.md DDL 中")
                continue
            col_def = None
            for line in ddl.splitlines():
                match = re.match(rf"\s*{re.escape(str(column))}\s+(.*)$", line)
                if match:
                    col_def = match.group(1)
                    break
            if col_def is None:
                errors.append(f"field_mapping.{api_field}: 列 {table}.{column} 不在 schema.md DDL 中")
                continue
            actually_not_null = ("NOT NULL" in col_def) or ("PRIMARY KEY" in col_def) or ("GENERATED" in col_def)
            if bool(column_spec.get("not_null")) != actually_not_null:
                errors.append(f"field_mapping.{api_field}: {table}.{column} 的 not_null 声明与 DDL 不一致")
            for name in column_spec.get("constraints", []):
                mapped_constraints.add(name)
                if not re.search(rf"CONSTRAINT\s+{re.escape(name)}\b", ddl):
                    errors.append(f"field_mapping.{api_field}: 约束 {name} 未在 {table} 的 DDL 中出现")
    ddl_constraints = set()
    for ddl in tables.values():
        ddl_constraints.update(re.findall(r"CONSTRAINT\s+(\w+)\b", ddl))
    for name in sorted(ddl_constraints - mapped_constraints):
        errors.append(f"schema.md 约束 {name} 未在 field_mapping.json 中被映射")
    for name in sorted(mapped_constraints - ddl_constraints):
        errors.append(f"field_mapping.json 约束 {name} 不在 schema.md DDL 中")
    return errors


def main() -> int:
    failures = []
    mapping_errors = check_schema_mapping()
    if mapping_errors:
        failures.extend(mapping_errors)
        print("[FAIL] schema.md <-> field_mapping.json")
        for message in mapping_errors:
            print("  -", message)
    else:
        print("[OK] schema.md <-> field_mapping.json：表、列、NOT NULL 与命名约束双向一致")
    files = sorted(path for path in HERE.glob("*.json") if path.name != "field_mapping.json")
    if not files:
        failures.append("examples 下没有样例 JSON")
    status_counts = {}
    for path in files:
        try:
            example = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001 - 自洽校验需要报告任意解析失败
            failures.append(f"{path.name}: JSON 无法解析: {exc}")
            print(f"[FAIL] {path.name}: JSON 无法解析: {exc}")
            continue
        errors = validate_example(example, path.stem)
        if type(example) is dict and type(example.get("expected")) is dict:
            status = example["expected"].get("status")
            status_counts[status] = status_counts.get(status, 0) + 1
        if errors:
            failures.extend(f"{path.name}: {message}" for message in errors)
            print(f"[FAIL] {path.name}")
            for message in errors:
                print("  -", message)
        else:
            print(f"[OK] {path.name}")
    print()
    if failures:
        print(f"FAILED: {len(failures)} 个问题")
        return 1
    summary = "、".join(f"{status}×{count}" for status, count in sorted(status_counts.items(), key=lambda item: str(item[0])))
    print(f"PASSED: {len(files)} 个样例（按期望状态 {summary}）+ field_mapping.json 自洽校验通过")
    print("样例 contract_status 全部为 not_executed：本脚本只校验契约与样例自洽，未启动服务、未连接数据库；真实接口与迁移仍待 M02/M03/M05 验证。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
