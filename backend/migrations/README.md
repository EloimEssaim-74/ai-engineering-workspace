# P02 专属测试库

2027-01-02 · M03 用户桌面真实验收 a9f7602 两轮 001–004 迁移、RLS 与 22 项 PostgreSQL 测试全部通过。见 [证据与复现命令](../../docs/M03.md)。下方为脚本说明及历史记录。

2027-01-02 · M03 验收脚本已修复 Windows pytest 临时目录 WinError 5。默认由 Python 在系统临时区创建唯一根，证据仍在 results。可先执行项目 infra/verify_m03.ps1 -PreflightOnly（不启动 Docker），必要时使用 -TempParent 指定现有可写目录。完整 M03 验收仍需普通桌面 PowerShell，不更改 ACL。

## M03 / v0.3

从普通桌面 PowerShell 7 执行项目 infra/verify_m03.ps1（完整路径和 PASS 见 [M03](../../docs/M03.md)）。先 001、002，再 003、004；迁移 SQL 以独立事务执行，升级不清空现有 M02 数据。每次验证使用独立 tmpfs 数据库与随机回环端口，验证 RLS、M02 与 M03 回归，然后停止本次容器。Python 不调用 Docker。M03 的实际 PostgreSQL 验收结果见顶部，SQLite 仅作本机测试。以下为 M02 历史说明；真实 M02 证据见 CTRL 20270102-m02.md。

## 2027-01-02 · 自动复验

在 backend 执行 uv sync --locked --group postgres，确保系统提供 libpq、Docker 本地 postgres:16 镜像，随后 .venv/Scripts/python.exe migrations/verify_pg.py。使用本机 Docker context，每轮创建独立临时容器，数据为 tmpfs，端口仅随机映射到回环。每次以迁移账号建表后切换 p02_app 测试，检查六表 FORCE RLS、跨租户读写、提交与回滚后同连接上下文，再跑四组 PostgreSQL 身份测试。容器单独停止并自动移除。连续两轮全部成功才通过。脚本不回退 SQLite。下方为手工诊断路径。

仅在独立空 PostgreSQL 实例建立 p02_disposable。禁止复用 P04 或其他集群。使用拥有建角色权限的迁移用户，在 backend 运行以下命令，PGHOST 设置为 127.0.0.1，PGPORT 指向专属实例。连接凭据由本机环境提供。

```powershell
psql -X -v ON_ERROR_STOP=1 -1 -d p02_disposable -f migrations/001.sql -f migrations/002_postgres.sql
psql -X -v ON_ERROR_STOP=1 -d p02_disposable -f tests/isolation/rls.sql
# P02_TEST_DSN 仅指向上述空库，迁移用户需能 SET ROLE p02_app
if (!$env:P02_TEST_DSN) { throw '缺少 PostgreSQL 测试连接' }
.venv/Scripts/python.exe -m pytest -s -q tests/isolation
```

迁移为一次性初始化，重建使用全新实例。postgres 依赖组已锁定 psycopg 3.3.3。业务使用非表所有者、无 BYPASSRLS 的 p02_app 权限，按请求独占连接。全局账号和会话由可信服务查询，不接受客户端提供的角色或 SQL。租户策略依赖服务设置事务上下文。测试中每例外层事务回滚，SQL 专项独立验证上下文为空及跨租户写入拒绝。

未设置 P02_TEST_DSN 时使用独立 SQLite 临时文件，只验证应用逻辑、外键和可重建性，不覆盖 PostgreSQL RLS。
