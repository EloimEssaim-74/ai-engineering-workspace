# RoboEval · 架构基线 02

[技术迁移报告](00-technology-migration.md)　·　[20 张 Mermaid 源图](atlas.md)　·　[20 页 PDF 图集](atlas.pdf)

- [00 技术迁移报告](00-technology-migration.md)
- [01 系统边界与设计不变量](01-system-overview.md)
- [02 V2 · 单机多用户毕业交付](02-v2-architecture.md)
- [03 V3 · 多 Worker 与离线训练](03-v3-architecture.md)
- [04 V4 · 工作流与设备边界](04-v4-architecture.md)
- [05 Rust 平台与执行器](05-rust-platform.md)
- [06 Python 算法运行时与 SDK](06-python-runtime.md)
- [07 Vue 3 与 TypeScript 工程](07-vue-frontend.md)
- [08 接口与通信协议](08-interprocess-protocol.md)
- [09 数据与事务](09-data-architecture.md)
- [10 部署拓扑](10-deployment.md)
- [11 性能与故障验证计划](11-performance-validation.md)
- [12 实施路线与回退点](12-migration-roadmap.md)

## 已批准决策

- [Rust 控制核心](../adr/001-rust-platform-core.md)
- [独立 Python 运行时](../adr/002-python-runtime-isolation.md)
- [先模块化单体](../adr/003-modular-monolith.md)
- [按语义选择通信](../adr/004-communication-protocol.md)
- [元数据与大文件分开](../adr/005-storage-strategy.md)

## 技术依据

通过 Context7 核对接口与实现范例。下列资料用于设计选型，具体依赖由各阶段锁文件决定。

- [Axum SSE](https://github.com/tokio-rs/axum/blob/main/examples/sse/src/main.rs)
- [SQLx SQLite](https://github.com/transact-rs/sqlx/blob/main/README.md)
- [Tokio process](https://github.com/tokio-rs/tokio)
- [Vue TypeScript Pinia](https://vuejs.org/guide/typescript/overview.html)
- [uv workspaces](https://github.com/astral-sh/uv/blob/main/docs/concepts/projects/workspaces.md)
- [Gymnasium](https://gymnasium.farama.org/)
- [ManiSkill](https://github.com/mani-skill/maniskill/blob/main/examples/tutorials/1_quickstart.ipynb)
- [PyTorch checkpoint](https://github.com/pytorch/pytorch/blob/main/docs/source/distributed/checkpoint.md)
- [Docker Compose](https://docs.docker.com/compose/)
- [Kubernetes jobs](https://kubernetes.io/docs/concepts/workloads/controllers/job/)
- [tonic grpc](https://docs.rs/tonic/latest/src/tonic/lib.rs.html)
