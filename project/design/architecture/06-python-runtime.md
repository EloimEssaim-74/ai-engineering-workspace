# Python 算法运行时与 SDK

[A06、A15](atlas.md) · 从 [xl_worker.py](../../RoboEval/packages/sim/src/roboeval_sim/xl_worker.py) 提取协议与上下文，保留 [xl_scene.py](../../RoboEval/packages/sim/src/roboeval_sim/xl_scene.py) 的物理适配。当前工作进程只认固定推动任务与 seed 42，尚非通用 SDK。

|计划接口|输入 → 输出|失败语义|
|---|---|---|
|describe / validate|版本、设备、环境签名 → 能力与原因|不兼容在排队前拒绝|
|ExperimentContext|Spec、目录与控制通道 → 事件、检查点引用|停止在安全点执行，清单封口后才发 finished|
|Task.reset / step|种子、动作 → Gymnasium 观测、奖励、terminated、truncated、info|超时与任务结束分开记录|
|Trainer / Policy|配置、数据或任务 → 权重、优化器状态、指标|记录实际训练范围，不把加载旧权重算重训|
|Evaluator|检查点、冻结协议 → 逐回合结果与录像|签名不匹配拒绝加载|

内部模块用 uv workspace，锁文件共享仅限依赖兼容的包。冲突的外部项目保留独立解释器与锁，SDK 通过适配器接入。张量、动作和回放缓冲留在计算端。先测热点再决定是否引入 PyO3。

[返回架构目录](README.md)
