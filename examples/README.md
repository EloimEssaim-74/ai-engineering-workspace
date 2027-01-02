# M01 契约样例与 M03 实测

本目录是 [docs/api.md](../docs/api.md) 与 [docs/schema.md](../docs/schema.md) 的机器可读夹具，**不是已运行的测试报告**，每份样例的 `contract_status` 都是 `not_executed`：表示它是原始契约期望，不随运行记录修改。真实结果记录于 M02（迁移）、M03（接口）与后续 M05（并发回归）的验收报告。

## 文件清单

| 文件 | 场景 | 期望状态 | 关键断言 |
| --- | --- | --- | --- |
| `01_create_success.json` | 首次创建，1250 分（12.50 元），note 带首尾空格 | 201 | 响应规范化 note=“午饭”；`created_at`/`id` 由服务端生成（占位符）；`expenses`+1、`expense_audit`+1；审计快照与支出一致 |
| `02_validation_zero_amount.json` | 金额 0 | 422 | `fields` 键 `amount_cents`；0 行写入；键未绑定 |
| `03_validation_negative_amount.json` | 金额 -1 | 422 | `fields` 键 `amount_cents`；0 行写入；键未绑定 |
| `04_validation_non_integer_amount.json` | 金额 12.5（非整数/误当元提交） | 422 | `fields` 键 `amount_cents`；说明 12.50 元必须换算成 1250 分 |
| `05_validation_future_date.json` | `spent_on`=2027-01-02，晚于业务今天 2027-01-01 | 422 | `fields` 键 `spent_on`；0 行写入；键未绑定 |
| `06_replay_same_payload.json` | 已存在键 `create-1250` 原支出；同键同规范化载荷重试（键顺序不同） | 200 | 响应体等于原支出投影：同一 `id`、同一 `created_at`；两表 0 新增 |
| `07_conflict_same_key_different_amount.json` | 同键 `create-1250`，金额由 1250 改 1300 | 409 | `IDEMPOTENCY_CONFLICT`、`fields={}`；原支出与审计不变；两表 0 新增 |
| `08_list_same_day_stable_order.json` | 2027-01-01 三笔，其中 F2/F3 `created_at` 相同 | 200 | 排序 F3→F2→F1（`spent_on DESC, created_at DESC, id DESC`），total=3；F4（2026-12-31）被过滤 |
| `09_validation_missing_idempotency_key.json` | 缺少 `Idempotency-Key` 头 | 422 | `fields` 键 `Idempotency-Key`；0 行写入；键未绑定 |
| `10_list_date_range_page1.json` | 过滤 2027-01-01..2027-01-01，limit=2、offset=0 | 200 | `items`=[F3,F2]，total=3 |
| `11_list_date_range_page2.json` | 同过滤条件，limit=2、offset=2 | 200 | `items`=[F1]，total=3；与 10 合并不重不漏 |
| `12_list_empty.json` | 过滤 2026-01-01..2026-01-31 无命中 | 200 | `items=[]`、`total=0`；默认 limit=20、offset=0 |
| `13_list_invalid_date_range.json` | `date_from` 2027-01-02 晚于 `date_to` 2027-01-01 | 422 | `fields` 键 `date_from`；不返回列表、不写库 |
| `field_mapping.json` | API 字段/规则 → 表列与命名约束映射 | — | 由校验器对照 docs/schema.md 的 DDL 做双向核对 |

## 固定时钟与占位符

- 所有样例使用固定时钟：`now_utc = 2027-01-01T12:00:00Z`，即 `Asia/Shanghai` 的 `2027-01-01T20:00:00+08:00`；`business_today = 2027-01-01`，`spent_on = 2027-01-02` 是未来日期。
- `$EXPENSE_ID`、`$CREATED_AT` 是占位符：表示由服务端生成的 UUID 与 UTC 创建时刻（`YYYY-MM-DDTHH:MM:SS.ffffffZ`）；`06` 使用具体值展示重放时读回原值、不重新生成。
- 规范化载荷与指纹按 `docs/api.md` 3.2 计算（Python `json.dumps(..., ensure_ascii=False, sort_keys=True, separators=(",", ":"))` 后取 SHA-256 小写 hex）；样例中的 `payload_sha256` 是 2027-01-01 已用 Python 3.12 计算出的值。

## 约定

- `expected.error.message` 只作示例，**文案不稳定**；客户端逻辑与校验器只依赖 `code` 与 `fields` 的键。
- `expected.db_delta` 是相对 `prior_state` 的期望变化行数。`prior_state` 中 `expenses` 列出持久化行（含内部列 `idempotency_key`、`payload_sha256`）；带 `expense_audit` 的样例同时列出审计行及其快照；列表样例只列 `expenses`，审计行由“每笔支出恰有一条 `expense_created` 审计”的契约另行覆盖。
- 响应中的支出对象只有 `id`、`amount_cents`、`spent_on`、`note`、`created_at` 五个字段，不含内部列 `idempotency_key`、`payload_sha256`。
- 失败请求（400/415/422）不占用幂等键，所以样例标 `idempotency_key_state: "unbound"`；`409` 只比较已绑定原支出的指纹，不改原记录。
- 样例不涉及凭据、真实账本或本机环境配置。

## 自洽校验

在 Windows PowerShell 7 下（本机 Python 3.12.14，位于 `C:\Users\ELESM\.local\bin\python3.12.exe`；其他环境用带 Python 3.10+ 与标准库的解释器即可）：

```powershell
$env:PYTHONUTF8 = '1'
& 'C:\Users\ELESM\.local\bin\python3.12.exe' -X utf8 .\examples\validate_examples.py
```

校验器只依赖标准库，检查内容：

1. 每份 JSON 可解析，`id` 与文件名一致，`contract_status` 为 `not_executed`，`clock` 等于固定时钟。
2. 按 `docs/api.md` 规则从请求推导结果：POST 的媒体类型/JSON/键/字段校验顺序与非法字段集合、规范化载荷与 SHA-256；GET 的查询参数校验、日期过滤、固定排序、分页与 `total`。
3. `prior_state` 行满足表约束语义（金额范围、日期边界、键/指纹格式、note 规范化、时间格式），且行内 `payload_sha256` 与字段重算一致；`expense_audit` 与对应支出快照一致，每笔至多/恰有一条 `expense_created` 审计（当样例列出审计行时）。
4. 重放样例（200）指纹与原支出一致且响应体逐字段等于原支出投影；冲突样例（409）指纹与原支出不同且原记录不动声明成立。
5. `field_mapping.json` 与 `docs/schema.md` 的 SQL DDL 双向核对：表、列、`NOT NULL` 与每个命名约束（`CONSTRAINT`）都存在且被引用。

**它不做什么**：不启动 HTTP 服务、不连接 PostgreSQL、不执行迁移/SQL、不验证并发与回滚。运行通过只说明样例与文档自洽；真实接口、迁移与并发必须独立验证。M01 历史运行（2027-01-01，M01 契约提交前）退出码 0，13 份样例与映射全部通过。

## 维护规则

改字段、状态码、排序或幂等语义时，先改 `docs/api.md` 与 `docs/schema.md`，再改本目录样例与 `field_mapping.json`，最后运行校验器。样例中任何“已验/通过”的表述都必须来自真实隔离环境运行记录（命令、退出码、日志、解释器/版本与数据库版本），在此之前保持 `not_executed` 与“待验”。

2027-01-02 在 4bbf389 的隔离 PostgreSQL 16.16 上执行 tests/test_m03_postgres.py，13/13 原始样例通过（results/m03-20270102203507115/postgres.log，exit 0）。原始 JSON 期望夹具不改；M05 并发专项仍待验，CTRL 待复核 M03。
