# 开发入口

先读 [阶段计划](docs/plan.md) 和 [当前交接](docs/handoff.md)，再检查 git status -sb、目标目录规则及已有锁文件。

M01 先写 docs/api.md，明确 POST /expenses 和 GET /expenses 的整数分金额、日期、幂等键、错误体及稳定排序。再写 docs/schema.md，映射支出、审计和唯一约束。最后在 examples/ 配置成功、校验失败和重放样例，逐字段核对。M01 契约阶段已结束。

后续按阶段补充环境、迁移、服务、测试与基准命令。收尾检查 git diff --check 和 git diff --cached --check，交接中记录未跟踪文件与待验项。

## M02

按 [迁移说明](db/README.md) 运行 static 和 test。db/001.up.sql 对齐 docs/schema.md，db/001.down.sql 仅用于空表。真实 PostgreSQL 验收通过后才进入 M03。

## M03

后端代码见 backend/ledger/，版本锁见 backend/requirements.lock。按 [M03 开发与验收报告](docs/m03.md) 运行独立桌面测试，或在 p04_dev 迁移通过后启动 Uvicorn。真实 PostgreSQL 事务验收已通过，CTRL 复核与合并前保持 M03 候选状态。
