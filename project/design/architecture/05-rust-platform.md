# Rust 平台与执行器

[A05、A11–A13](atlas.md) · 已有 [executor](../../RoboEval/crates/executor/src/main.rs)。V2 增加 server 组装入口，先用模块分隔职责，出现独立构建与部署需求后再拆 crate。

|模块|计划公开操作|依赖约束|
|---|---|---|
|api|authenticate、submit、subscribe、stop|Axum DTO → 用例，不能直接启动进程|
|application|submit_run、claim_next、finalize_run|管理权限和短事务，不持锁等待子进程|
|domain|can_execute、transition、validate_signature|仅纯领域值与规则|
|persistence|claim_slot、append_event、save_manifest|SQLx 适配仓储端口，检查修订号|
|executor / worker|launch、inspect、stop、reconcile|V2 本机 Job Object，V3 节点租约|
|telemetry / artifacts|publish、verify、open_authorized|只暴露已授权文件和已提交事件|

任务领取与尝试创建同事务，提交后启动。启动失败须分辨已知未启动和身份未知。前者记录失败，后者阻塞领取并核实。异步服务处理连接，阻塞式执行器不得阻塞 Tokio 事件线程。独立进程保持 Windows 生命周期管理。

[返回架构目录](README.md)
