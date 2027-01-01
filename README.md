# 分布式系统与后端工程

拟用 Go 构建可恢复任务服务。核心问题是服务落盘后、响应返回前崩溃，客户端重试会不会重复创建任务？

当前仅有目录与设计。见 [路线](docs/plan.md)、[交接](docs/handoff.md) 和 [协作规则](AGENTS.md)。
依据 [课程 B5](../../../../03_Learning/c01_learning/course_plan.md)。以 [t04](../../f01_labs/t04_durable_workflow/README.md) 为单机对照，独立实现，不跨项目导入。课程实验单列证据。

## 开发导航

[本机开发入口](DEVELOPMENT.md) · [实验记录规范](results/README.md)

计划由单个协调器接收任务，多个独立 worker 通过 RPC 领取并回报结果。第一版允许任务重试，限制同一任务只有一个被接受的最终结果。协调器故障期间暂停服务，恢复能力单独验证。
