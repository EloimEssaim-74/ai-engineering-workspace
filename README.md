# 全栈与数据库工程

M01 契约已定稿。M02 [PostgreSQL 迁移与验收](db/README.md) 已通过 PostgreSQL 16.16 双轮实测，M03 FastAPI 已实现，已通过桌面 PostgreSQL 16.16 实库验收，待 CTRL 复核。对应 B2 React 和 B3 数据库。

以 [t06 记账本](../../f01_labs/t06_ledger_app/README.md) 为只读参考。暂定 React + TypeScript、FastAPI 和 PostgreSQL。原练习使用 SQLite，不能据此推定 PostgreSQL 验证通过。

见 [阶段计划](docs/plan.md) · [开发入口](DEVELOPMENT.md) · [协作规则](AGENTS.md) · [交接](docs/handoff.md)

主代理维护 docs/ 与 examples/。frontend/、backend/、db/、infra/、tests/、benchmarks/ 分别维护页面、接口、数据库、环境、回归测试与性能实验。data/ 仅放本机合成数据，results/ 保存逐轮证据。

M03 开发与桌面验收见 [后端事务报告](docs/m03.md)。普通 PowerShell 7 从项目根运行 pwsh -NoProfile -File ./infra/verify_m03.ps1 -PullIfMissing，期望 PASS M03 PostgreSQL acceptance 与退出码 0。
