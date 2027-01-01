# 五项目周看板 · 2027-01-01

|项目|阶段|目标|小时|本周验收|
|---|---|---|---:|---|
|[P01 · 微积分 M01：共享图与重复反传独立实现](../01_micrograd/docs/handoff.md)|M00|S4|10|先写 x*x 与共享节点反传测试，再实现 Value|
|[P02 · 知识库 M01：BGE 编码与检索验证](../02_enterprise-agent-rag/docs/handoff.md)|M00|S4|14|独立实现 BGE，验证缺模型、前缀、512 维、批次顺序|
|[P03 · 分布式 M01：Go RPC 幂等提交](../03_distributed-backend/docs/handoff.md)|M00|S3|8|验证 Go race，定义 Submit/Get 幂等冲突并测并发|
|[P04 · 全栈账本 M01：API 与迁移契约](../04_fullstack-db/docs/handoff.md)|M00|S3|6|核对 t06 锁，起草账本 API，测金额非法与迁移回滚|
|[P05 · RoboEval M03.1：判定器接入 worker](../../../../05_Graduation/gradu_repo/docs/handoff.md)|M02.9|S4|16|定义 Reach、Push 成功与超时条件，CPU 取帧演示并留日志|

## 公共基础设施（CTRL）

2027-01-01 · [Platform](../../../Platform/README.md) 独立提交 `e764f6c`：统一入口/`doctor`、22 项测试、端口与 GPU 租约、每任务 Docker/数据库隔离栈、跨项目测试 runner。真实 Docker 栈已起停验证；旧公共服务与五项目仓库未动。下一步按需使用，P02–P04 就绪后再接 profile。
