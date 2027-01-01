# P02 专属测试库

仅在独立空 PostgreSQL 实例建立 p02_disposable。禁止复用 P04 或其他集群。使用拥有建角色权限的迁移用户，在 backend 运行以下命令，PGHOST 设置为 127.0.0.1，PGPORT 指向专属实例。连接凭据由本机环境提供。

```powershell
psql -X -v ON_ERROR_STOP=1 -1 -d p02_disposable -f migrations/001.sql -f migrations/002_postgres.sql
psql -X -v ON_ERROR_STOP=1 -d p02_disposable -f tests/isolation/rls.sql
# P02_TEST_DSN 仅指向上述空库，迁移用户需能 SET ROLE p02_app
if (!$env:P02_TEST_DSN) { throw '缺少 PostgreSQL 测试连接' }
.venv/Scripts/python.exe -m pytest -s -q tests/isolation
```

迁移为一次性初始化，重建使用全新实例。测试需要 psycopg 3，当前离线环境无法锁定该可选包。业务使用非表所有者、无 BYPASSRLS 的 p02_app 权限，按请求独占连接。全局账号和会话由可信服务查询，不接受客户端提供的角色或 SQL。租户策略依赖服务设置事务上下文。测试中每例外层事务回滚，SQL 专项独立验证上下文为空及跨租户写入拒绝。

未设置 P02_TEST_DSN 时使用独立 SQLite 临时文件，只验证应用逻辑、外键和可重建性，不覆盖 PostgreSQL RLS。
