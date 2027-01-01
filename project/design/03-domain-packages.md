# 03 领域模型与模块设计

[Cargo 模块与端口](architecture/05-rust-platform.md) · [uv 与算法接口](architecture/06-python-runtime.md) · [Vue 功能分层](architecture/07-vue-frontend.md)

## 用一个问题检验模型

要解释一次 Push 成功率，沿评测 Run 找协议快照、逐回合结果及输入检查点。由检查点反查 Attempt、训练 Run、获批版本和参数。评分来源与训练来源分开保留，训练曲线不能替代评测结果。

```mermaid
erDiagram
  USERS ||--o{ MEMBERS : joins
  PROJECTS ||--o{ MEMBERS : grants
  PROJECTS ||--o{ RELEASES : owns
  RELEASES ||--o{ REVIEWS : receives
  PROJECTS ||--o{ EXPERIMENTS : groups
  EXPERIMENTS ||--o{ RUNS : contains
  RELEASES ||--o{ RUNS : pins
  USERS ||--o{ RUNS : submits
  RUNS ||--|| SPECS : freezes
  RUNS ||--o| ATTEMPTS : launches
  RUNS ||--o{ EVENTS : records
  ATTEMPTS ||--o{ ARTIFACTS : creates
  RUNS ||--o{ INPUTS : consumes
  ARTIFACTS ||--o{ INPUTS : references
```

## 聚合与权限

Project 决定成员资格。管理员登记并审核只读 Release，成员仅编辑获授权草稿，修改后形成新候选。管理员可停本项目运行，成员仅停自己的运行。撤销版本时取消队列项，对活动项请求停止。旧结果保留，读取仍查项目权限。

Experiment 维护研究目标。Run 是状态转换的唯一业务入口，持久化 RunSpec 及事件。V2 人工重跑新建 Run，parent 指向原运行。Attempt 表示实际执行，未领取时不存在。Artifact 仅发布核验后的清单，输入引用同项目已有产物。V3 自动重试才增加尝试序号。

Task 描述目标、成功条件与奖励，Environment 提供物理步进，Embodiment 按型号组合控制器、执行器与传感器。模型可独立替换或由算法封装。协议匹配观测维度、单位、动作边界和控制周期。V3 离线训练以 Dataset 代替环境，控制服务不依赖具体训练器。

## 推荐包与可替换接口

| 包 | 公开操作 | 不允许的依赖 |
|---|---|---|
| frontend/features | project、run、compare、preview，通过 api client 交互 | 数据库、执行端文件路径 |
| Rust api | 路由、会话、DTO、错误翻译 | 直接启动进程 |
| application | SubmitRun、ClaimNext、StopRun、FinalizeRun，组合事务和权限 | 具体 GPU 库 |
| domain | Release.canExecute、Run.transition、Protocol.validate | Axum、SQL、文件 IO |
| ports | UnitOfWork、RunRepository、RuntimeGateway、ArtifactStore | 实现包 |
| Rust infrastructure | SQLite、只读快照、本机进程、存储 | 页面逻辑 |
| contracts | 命令、事件、能力描述版本 | 框架专属对象 |
| Python SDK | 加载清单、生命周期、心跳、产物发布 | 控制库写权限 |
| plugins | PPO、外部项目、仿真、设备与指标 | Web 路由 |

```mermaid
flowchart LR
  web["Rust API"] --> application["Rust 应用服务"]
  application --> domain
  application --> ports
  infrastructure --> ports
  infrastructure --> contracts
  runtime["Python SDK"] --> contracts["版本化 JSONL"]
  plugins --> SPI["运行时插件协议"]
  runtime --> SPI
```

启动入口负责装配。Gateway.launch(attempt, specRef) 返回执行标识，inspect(attempt) 返回身份与退出事实，stop(attempt) 可重复。标准插件提供 describe、validate、start、stop 和事件输出。外部项目通过登记入口和参数映射启动，解析器只发布约定指标；缺少指标标记未知，不补零。用假网关验证控制流程，用固定轨迹验证指标，再做本机集成。
