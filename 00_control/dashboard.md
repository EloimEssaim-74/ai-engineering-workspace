# 五项目周看板 · 2027-01-01

|项目|阶段|目标|小时|本周验收|
|---|---|---|---:|---|
|[P01 · 微积分 M01：共享图与重复反传独立实现](../01_micrograd/docs/handoff.md)|M00|S4|10|先写 x*x 与共享节点反传测试，再实现 Value|
|[P02 · 知识库 M01：BGE 编码与检索验证](../02_enterprise-agent-rag/docs/handoff.md)|M00|S4|14|独立实现 BGE，验证缺模型、前缀、512 维、批次顺序|
|[P03 · 分布式 M01：Go RPC 幂等提交](../03_distributed-backend/docs/handoff.md)|M00|S3|8|验证 Go race，定义 Submit/Get 幂等冲突并测并发|
|[P04 · 全栈账本 M01：API 与迁移契约](../04_fullstack-db/docs/handoff.md)|M00|S3|6|核对 t06 锁，起草账本 API，测金额非法与迁移回滚|
|[P05 · RoboEval M03.1：判定器接入 worker](../../../../05_Graduation/gradu_repo/docs/handoff.md)|M02.9|S4|16|定义 Reach、Push 成功与超时条件，CPU 取帧演示并留日志|

## GitHub 总远端库

2027-01-01 · [GitHub 总远端库](git-workflow.md) 首次推送完成：`https://github.com/EloimEssaim-74/ai-engineering-workspace`（public），共 14 个远端分支，默认 `control/main`。后续每日由总控先拉取远端，项目本地开发和验证后，经总控审核再合并/推送；P02 尚无远端分支。首次推送不含未提交 WIP 与未跟踪产物。

## 公共基础设施（CTRL）

2027-01-01 · [Platform](../../../Platform/README.md) 独立提交 `e764f6c`：统一入口/`doctor`、22 项测试、端口与 GPU 租约、每任务 Docker/数据库隔离栈、跨项目测试 runner。真实 Docker 栈已起停验证；旧公共服务与五项目仓库未动。下一步按需使用，P02–P04 就绪后再接 profile。

## 放行记录 · 2027-01-01

- P03 工具链已就绪：Go 1.27.5 + MSYS2 MinGW-w64 GCC 16.2.0，`CGO_ENABLED=1`，goroutine/channel 的 `go test -race` 冒烟退出 0。放行 [M01 RPC 契约](../03_distributed-backend/docs/api.md) 后续实现与并发/取消测试；不开 M02/M03。
- P04 采用默认口径：单用户单账本幂等键永久唯一不复用、同键同载荷返回原支出、异载荷 409；`spent_on` 仅今天及以前（Asia/Shanghai）；金额正整数分。放行 [M01 契约](../04_fullstack-db/docs/api.md) 的 `docs/api.md`、`docs/schema.md`、`examples/**` 与交接；M02 未开。
- P01/P02 放行范围保持不变：P01 仅用户独立实现 M01；P02 仅 M01 第 01 关 BGE。P05 不改。放行不等于验收完成。
