# 2027-01-01 初始交接

已建立独立仓库与职责说明。尚无依赖锁、迁移、服务或测试。没有复制 t06 代码。业务场景与技术栈为初拟。

下一步由主代理对照 t06 的 DEVELOPMENT.md、backend/uv.lock 和 frontend/pnpm-lock.yaml，起草 docs/api.md。功能与回滚均待验。每轮在此记录变更、命令、结果、阻塞与下一步。

## 2027-01-01 · M00

[阶段计划](plan.md) 已建立，新增环境和性能验证职责。下一步 M01 按 DEVELOPMENT.md 拟定接口、表结构与样例。待决定幂等键保留期和日期边界。未运行应用或数据库实验。

## 2027-01-01 · M01（契约与样例，未执行）

状态：**M01 契约与样例已完成，待验**。未开始 M02；没有服务实现、迁移文件、测试运行或数据库实验。`docs/plan.md` 中 M01 的状态列未改（不在本轮批准范围），以本交接为准。

- 已确认口径（用户 2027-01-01 裁决）：幂等键作用域为单用户单账本、账本内唯一；首版无 TTL，随原支出永久保留，不允许复用；同键同规范化载荷返回原支出且不新增记录（200，响应体与首次 201 逐字段相同）；同键不同规范化载荷 409 `IDEMPOTENCY_CONFLICT`，原记录不变；`spent_on` 仅允许 Asia/Shanghai 业务今天及以前，未来日期拒绝；金额为整数分且必须为正。
- 本次文件变更（仅这些）：`docs/api.md`（新建，v1 契约：`POST /expenses`、`GET /expenses`、错误体、幂等与事务语义、固定排序）；`docs/schema.md`（新建，PostgreSQL DDL 契约：`expenses`、`expense_audit` 两表、命名约束、M06 索引对照）；`examples/01`–`13` 共 13 份样例、`examples/field_mapping.json`、`examples/README.md`、`examples/validate_examples.py`；本交接。M00 基线内容（含 `AGENTS.md` 4 行跨端块）保留在 `255b92d`。
- 契约要点：幂等键走请求头 `Idempotency-Key`（1–64 字符，`A-Za-z0-9._:-`，区分大小写、不裁剪）；POST 成功 201、同键同载荷重放 200、同键异载荷冲突 409、校验失败 422、非 JSON 对象 400、媒体类型错 415、未预期失败 500；错误体 `{"error":{"code","message","fields"}}`，`message` 文案不稳定；函数级字段校验先于幂等判定，失败不绑定键；固定排序 `ORDER BY spent_on DESC, created_at DESC, id DESC`，`total` 为过滤后总数；金额上限 `100000000` 分沿用 t06 ADR-01 口径，与“幂等键放请求头”均为 M01 补充的工程约束，已在 `api.md` 标注。
- 执行命令与结果（本机 2027-01-01，Python 3.12.14 位于 `C:\Users\ELESM\.local\bin\python3.12.exe`）：
  - `git -C 04_fullstack-db status -sb`：分支 `feat/m01-contract`（M00 基线 `255b92d` 已提交，含 AGENTS.md 未暂存 4 行的核对保留）；提交前工作区仅有 M01 新文件。
  - `python3.12.exe -X utf8 examples\validate_examples.py`：退出码 0；`[OK] schema.md <-> field_mapping.json`，13 个样例全部 `[OK]`（200×5、201×1、409×1、422×6）。该脚本只校验契约与样例自洽，**不启动服务、不连接数据库、不执行 DDL**。
  - 内存篡改负向自测（改 01 金额、改 06 重放 ID、对调 08 排序、把 07 改为同金额）：4 项均被检出，`NEGATIVE_SELFTEST=PASS`（未写入文件）。
- 未验证/阻塞：本机 `psql` 此前缺失、Docker 守护进程连接此前未验证，**均未重新核实，不得写成已通过**；M01 文档与样例不依赖 psql/Docker。无依赖锁、无迁移、无服务代码、无真实接口/并发/回滚测试记录、无数据库实验记录。
- 下一步（M02，需另行 claim 后才开始）：核实本机 Docker/psql、PostgreSQL 版本与隔离测试库 → 在 `infra/`、`db/` 写本地 PostgreSQL 与迁移 → 按 `schema.md` 落地并验证空库升级/回退/再升级、负金额与孤立审计被拒、唯一约束与事务回滚。M06 再比较列表索引前后执行计划、缓冲区与耗时；当前不预建列表索引。
- Git/relay：M01 文件本地提交于 `feat/m01-contract`（提交信息 `M01: 定稿账本 API 与 schema 契约及样例`），未推送；relay P04 本轮 save 后 release。根 `HANDOFF.md` 与 Vault 首页未改（本轮范围仅 M01 文档、样例与本交接，汇总交 CTRL）。

## 2027-01-01 · CTRL 汇总 · M02 阻塞

基线 41293c4，分支 feat/m02-postgres。助手编写 infra/pg.py、db/001.*.sql、db/check.sql 和迁移说明。契约仅修正垂直制表符 SQL 写法为八进制 013，保留字母 v。API 不变。审查覆盖测试资源隔离、空表回退保护和 M06 索引边界。

Windows 本机，CPython 3.13，results/m02-20270101220941/ 下 static.log 退出 0（13 样例、映射与 DDL 文本一致），test.log 退出 1（docker run 连接 desktop-linux 管道被拒，尚未创建容器）。default 管道也拒绝访问，未找到本机 postgres.exe、initdb.exe 或 psql，软件源 DNS 不可用。无真实 SQL 成败证据，版本、冷启动及重复启动待验。无用户数据、P02 资源操作或远端操作。

下一步在可访问本机 Docker 且已备镜像的执行环境按 [说明](../db/README.md) 重跑并保存两轮证据。工程 C 未通过，个人 D 未验。M03 须等待 M02 实库通过，再另行领取，单事务写入支出及审计，唯一冲突回滚后按指纹读取。未开发接口和前端。

CTRL 请同步任务池、看板、根与分区交接、Vault 首页，P04 单仓不写共享路径。变更记录见本节。无课程、知识卡、Zotero 更新，无可计入简历的实测结论。性能评估留 M06。

### 2027-01-01 22:24 · P04 M02 权限复测

基线 a558c4c。Python 3.13 -X utf8 -u infra/pg.py test 退出 1，见 results/retry-20270101222420/test.log。13 样例与 DDL 一致性通过，docker run 在创建容器之前被拒。两个本地 context 的 docker version 均失败，直接用 .NET NamedPipeClientStream 分别测试 docker_engine 与 dockerDesktopLinuxEngine，In 和 InOut 均 Access denied。whoami /groups 显示 docker-users 已启用，当前进程 Low Mandatory Level。疑似受限执行上下文，未确定具体 ACL 或权限变化时间。未调整主机权限。CTRL 请在普通桌面 PowerShell 核对 docker --context desktop-linux version 后按 db/README.md 重跑；C 阻塞、D 待验、M03 未放行。仅诊断，无接口、课程、简历或性能变化。

### 2027-01-02 · CTRL P04-M02-R · 仍阻塞

沿用 feat/m02-postgres 的 13aa79e 与原迁移。Windows 低完整性令牌，docker-users 已启用。Docker CLI 29.5.3，当前 desktop-linux 端点 dockerDesktopLinuxEngine 和 default 端点 docker_engine 均拒绝访问。服务查询退出 5，Desktop 状态、Server 版本和镜像检查退出 1。未复现总控的管道不存在，无法确认服务是否启动、镜像是否存在或具体 ACL。Platform 有独立 Compose 栈，仍依赖 Docker，未操作。PATH 和可读磁盘未发现原生工具，磁盘扫描退出 2，有不可读路径。

- results/m02-r-20270102144054 保存原始环境与基线复跑，CPython 3.13.18，static 0，test 1。
- 新增 infra/retest.ps1、infra/native_pg.py，提取 infra/pg.py 共用验收。py_compile 0。results/m02-r-20270102144219422 的 static 0、test 1（Docker 管道拒绝），results/m02-r-20270102144221214 的 static 0、native 1（缺 pg_ctl）。13 样例和 DDL 一致性通过。
- 技术债：两种入口仅验证到环境失败，全部 11 项数据库验收待实测。下一步按 db/README.md 在普通桌面复跑，核对退出码、最终标记与两轮证据后再由 CTRL 放行。助手工程 C 阻塞，个人 D 未验，M03 未开始。无接口、公共资源或性能变更，无课程与简历结论。

### 2027-01-02 · M02-R 桌面 9009 修复

桌面 results/m02-r-20270102144525040 确认 Server 29.5.3 可达，缺 postgres:16-bookworm，WindowsApps 占位 python 退出 9009。脚本已改为版本探测，子进程使用 UTF-8。results/m02-r-20270102144704166 自动选择 uv CPython 3.13.18，static 0，Agent 仍被 Docker 管道拒绝。显式无效解释器拒绝符合预期。下一步普通桌面运行 pwsh -NoProfile -File ./infra/retest.ps1 -PullIfMissing。下载分支及实库仍待验，CTRL 暂不放行 M03。

### 2027-01-02 · CTRL M02-R 实库通过，待复核

用户桌面在 9fefd40 执行 pwsh -NoProfile -File ./infra/retest.ps1 -PullIfMissing。P04 复核 results/m02-r-20270102144814700/ 的 env.log、commands.log、pull.log、static.log 和 test.log。Python 3.13.18，postgres:16-bookworm，PostgreSQL 16.16，p04_test，UTF8。static 与 test 均为 0，末行 PASS independent rebuilds。

两轮独立空库均通过 001 升级、16 列映射与四索引、回退和再升级、双表快照及大小写键、回滚后总行数 0，跨轮目录一致。每轮 24 个预期拒绝，包括 23514 ×16、23502 ×2、22001 ×2、23503 ×2（孤立审计与限制删除）、23505 ×2（重复键与重复事件）。历史失败日志保留。

实测后仅调整复验脚本的输出编码及文档。results/m02-r-20270102144923712 以 CP936 启动，13 个静态样例中文正常并恢复 CP936。Agent 的 Docker 预检仍受限，此轮未重跑实库。原生入口待验。助手实现，用户执行桌面复验，个人 D 未验。请 CTRL 更新共享状态并复核 M02 工程 C，另行放行 M03 事务与失败回滚。未开发 HTTP、前端或并发测试。

## 2027-01-02 · CTRL P04 M03 开发候选

基线 f0cc64b，M02 已经 CTRL 验收及主线快进（rev 166）。从 main 建 feat/m03-backend。新增 FastAPI 应用工厂、严格输入/响应模型、SHA-256 指纹、独立 psycopg 连接、参数化 SQL、双表原子事务、唯一键异常回滚后读原记录和稳定日期分页。M01/M02 业务契约及迁移未变。具体文件、接口、成功和失败用例、复验及技术债见 [M03 报告](m03.md)。

本次本机 CPython 3.13.18 的 HTTP 层测试 10/10、13 个样例静态与 DDL parity 通过，见 results/m03-local-20270102200753997/，compileall 0、PS AST 无语法错误。19 个本机 HTTP/运行时依赖版本通过兼容检查，完整 psycopg 驱动与依赖锁同步因离线缓存缺失未通过（保留 results/m03-20270102200657139/dependencies.log）。HTTP 测试客户端弃用警告待后续处理。按用户授权未启动 Docker/数据库，真实 13 份 M01 HTTP 样例、5 个实库测试方法（包含真实 HTTP 启动）、M02 实库回归均待用户执行；不以静态或 mock 数据认定实库通过。

下一步普通 PowerShell 7 在 P04 项目根运行 pwsh -NoProfile -File ./infra/verify_m03.ps1 -PullIfMissing，保留 results/m03-时间戳/，期望 PASS M03 PostgreSQL acceptance 且退出 0。若失败，保留日志交 P04 修复。CTRL 请按实际证据复核 C，个人 D 待验；共享看板/任务池、分区与根交接、Vault 由 CTRL 汇总。暂无新增性能、个人掌握、论文、课程或简历指标。未进入 M04/M05/M06，不操作远端或 P02。

### 2027-01-02 · Codex 接续与 M02/M03 验收收尾

用户桌面返回 PASS M03 PostgreSQL acceptance / exit 0，已复核 results/m03-20270102203507115/ 原始证据（绑定 4bbf389）。21 项依赖安装/兼容检查通过，PostgreSQL 16.16 的 M02 单轮迁移回归、24 个预期拒绝、10 组 HTTP 校验、13/13 真库接口样例、5/5 实库测试及 Uvicorn 回环烟测通过，临时容器已停止。审计触发器导致预期 RaiseException，回滚后同键重试成功；详细结果见 [M03 验收报告](m03.md)。M02 f0cc64b 已合 main 且迁移未变，不重复合并。M03 工程实库已通过，待 CTRL 最终复核及合并；个人 D 未验，M04 未开始。本轮仅修改说明和结果摘要，未改代码、迁移、远端、公共 Platform 或其他仓。CTRL 汇总共享任务池、看板、分区/根交接及 Vault；课程、Zotero、性能/并发和独立掌握均无新证据。
