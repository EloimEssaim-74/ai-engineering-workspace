# RoboEval 架构图集

图中除 A12 的本机控制链路外，系统集成均为目标设计。实测范围见 [M02.9](../../RoboEval/docs/m029.md)。

## A01 V4 总体架构

```mermaid
flowchart TB
 U["Vue 3 · TypeScript / 管理平台 · 实验工作台 · 实时监控 · 对比回放"]
 U <-->|HTTP · SSE · 按需 WebSocket| R["Rust API · 会话授权 · 实验与版本 · 模型与数据集"]
 R --> W["工作流 · 设备分配 · 运行监督"]
 R --> E["事件排序 · 审计 · 产物核验"]
 E --> DB[("SQLite / PostgreSQL")]
 W <-->|节点协议| A["Rust Worker · 环境与进程管理"]
 A -->|事件与清单| E
 A <-->|本地 JSONL| P["Python SDK · 参数校验 · 生命周期 · 指标聚合"]
 P --> S["在线仿真与 PPO"]
 P --> L["离线模仿学习"]
 P --> I["推理与评测"]
 S --> N["ManiSkill / PhysX / Vulkan"]
 S & L --> G["PyTorch / CUDA"]
 L & I --> F[("轨迹 · 模型 · 视频")]
 E -->|按 ID 核验| F
 I -.授权.-> H["设备服务 · 限位 / 急停 / 看门狗"]
 classDef core fill:#ffebd5,stroke:#c47b33
 classDef compute fill:#dbf5ee,stroke:#168570
 class R,W,E,A core
 class P,S,L,I compute
```

## A02 V2 单槽交付

```mermaid
flowchart TB
 UI["Vue 工作台"] -->|HTTP| API
 subgraph R["Windows · Rust 模块化单体"]
 API["会话 / 权限"] --> UC["提交与审核"] --> Q["单槽队列"]
 Q --> X["本地执行器"]
 X --> Z["事件与终态核验"]
 end
 Z -->|SSE| UI
 UC & Q & Z --> DB[("SQLite")]
 X <-->|JSONL| PY["Python SDK · 独立进程"]
 PY --> SIM["ManiSkill · XLeRobot"]
 PY --> PPO["PyTorch · PPO / 评测"]
 PY --> F[("Attempt 文件目录")]
 Z -->|核验清单| F
```

## A03 V3 多训练范式

```mermaid
flowchart LR
 C["Rust 调度器"] -->|设备 A| A["Worker A"]
 C -->|设备 B| B["Worker B"]
 A --> S["仿真采集"] --> D[("冻结轨迹")]
 D --> L["ACT 离线训练"]
 B --> L
 L --> M[("检查点")]
 M --> E["回到仿真评测"]
 A --> E
 E --> R["同协议报告"]
```

## A04 版本演进

```mermaid
flowchart LR
 A["M02.9 · 已验证本地进程"] --> B["V2 · 单槽与毕业交付"]
 B -->|并行任务需求| C["V3 · 多 Worker 与 S4"]
 C -->|独立伸缩或隔离| D["V4 · 工作流与按需拆分"]
 C -->|写锁争用实测| P["PostgreSQL"]
 D -->|多机运维需求| K["Kubernetes"]
 D -->|设备准入| H["S6 试验"]
```

## A05 Rust 依赖方向

```mermaid
flowchart TD
 Entry["启动与依赖装配"] --> Web["HTTP / SSE"]
 Web --> App["应用用例"]
 App --> Domain["领域规则"]
 App --> Ports["存储与执行端口"]
 SQL["SQLx 适配"] --> Ports
 Exec["本机执行器"] --> Ports
 Remote["远端 Worker 网关"] --> Ports
 Exec & Remote --> Proto["协议 DTO"]
 Entry --> SQL & Exec
```

## A06 Python 算法运行时

```mermaid
flowchart TB
 SDK["Python SDK · 校验配置与控制"] --> Mode{"运行类型"}
 Mode -->|在线| Env["Gymnasium 任务"]
 Env <-->|本地张量| Policy["PyTorch 策略"]
 Env --> Sim["ManiSkill · XLeRobot"]
 Mode -->|离线| Data["版本化数据集"] --> Train["ACT 训练"]
 Mode -->|评测| Eval["加载策略与测试协议"]
 Eval --> Env
 Policy & Train & Eval --> Output["指标聚合与产物清单"]
 Output --> SDK
```

## A07 Vue 前端

```mermaid
flowchart TB
 Router["Vue Router"] --> Portal["管理平台"] & Studio["实验工作台"]
 Portal & Studio --> Store["Pinia · 项目 / 草稿 / 运行"]
 Store --> Provider{"数据源"}
 Provider --> Demo["Demo 内存"]
 Provider --> Mock["Mock 固定样本"]
 Provider --> Live["Live · OpenAPI 类型客户端"]
 Live <-->|HTTP / SSE| Rust["Rust 服务"]
 Store --> Charts["ECharts"]
 Studio --> Media["视频回放 / Three.js"]
 Media -->|授权媒体| Rust
```

## A08 领域模型

```mermaid
classDiagram
 Project "1" --> "*" Release : 登记
 Release "1" --> "*" Review : 审核
 Project "1" --> "*" Experiment
 Experiment "1" --> "*" Run
 Release "1" --> "*" Run : 绑定
 Run "1" --> "1" Spec : 冻结
 Run "1" --> "0..1" Attempt
 Attempt "1" --> "*" Artifact
 Run "1" --> "*" Event
 Artifact "*" --> "*" Run : 评测输入
```

## A09 SQLite 关系

```mermaid
erDiagram
 users ||--o{ members : joins
 projects ||--o{ members : scopes
 projects ||--o{ releases : owns
 releases ||--o{ reviews : audits
 projects ||--o{ experiments : groups
 experiments ||--o{ runs : contains
 releases ||--o{ runs : binds
 users ||--o{ runs : submits
 runs ||--|| specs : freezes
 runs ||--o| attempts : executes
 runs ||--o{ events : orders
 attempts ||--o{ artifacts : emits
 runs ||--o{ inputs : consumes
 artifacts ||--o{ inputs : feeds
```

## A10 运行状态

```mermaid
stateDiagram-v2
 [*] --> PENDING
 PENDING --> CANCELLED : 取消或撤销
 PENDING --> RUNNING : 原子领取
 RUNNING --> STOPPING : 接受停止
 RUNNING --> SUCCEEDED : 结果核验
 RUNNING --> FAILED : 确认失败
 RUNNING --> INTERRUPTED : 确认中断
 STOPPING --> STOPPED : 停止完成
 STOPPING --> SUCCEEDED : 先完成
 STOPPING --> FAILED : 执行失败
 STOPPING --> INTERRUPTED : 异常中断
 note right of RUNNING
   暂停与失联核实期间保留占槽
 end note
```

## A11 训练提交与执行

```mermaid
sequenceDiagram
 participant V as Vue
 participant R as Rust
 participant D as SQLite
 participant P as Python
 V->>R: POST runs + 幂等键
 R->>D: 授权校验并冻结配置
 R-->>V: run_id
 R->>D: 重验 Release 并原子领取
 R->>P: launch 尝试与快照
 P-->>R: ready
 loop 运行中
 P-->>R: heartbeat / metric
 R->>D: 去重并分配 seq
 R-->>V: SSE
 end
 P-->>R: finished + 清单
 R->>D: 核验退出与产物后提交终态
```

## A12 暂停恢复与停止

```mermaid
sequenceDiagram
 participant U as 本机终端
 participant R as Rust
 participant P as Python
 U->>R: pause
 R->>P: pause + command_id
 P-->>R: ack paused
 P-->>R: heartbeat 同一步
 U->>R: resume
 R->>P: resume
 P-->>R: ack running
 U->>R: stop
 R->>P: stop
 P-->>R: ack stopping
 P->>P: 关闭录像并回读
 P-->>R: finished stopped
 R->>R: 等待退出并核对清单
```

## A13 失联核实

```mermaid
sequenceDiagram
 participant S as 监督器
 participant W as Worker
 participant D as 状态库
 S->>D: 标记待核实并保留槽位
 S->>W: inspect 尝试与进程身份
 alt 同一进程仍存活
 W-->>S: 身份与最新序号
 S->>D: 补齐事件后恢复监督
 else 已确认退出
 S->>D: 按退出事实与清单定终态
 else 无法确认
 S->>D: 保留占用并通知管理员
 end
```

## A14 双策略评测

```mermaid
sequenceDiagram
 participant V as 工作台
 participant R as Rust
 participant E as Python 评测器
 participant F as 产物库
 V->>R: 两个检查点与冻结协议
 R->>R: 校验归属及环境签名
 loop 每个策略
 R->>E: 相同种子和场景
 E->>F: 逐回合记录与录像
 E-->>R: 指标与清单
 R->>F: 核对数量和完整性
 end
 R-->>V: 对照报告与 CSV
```

## A15 专家轨迹与离线训练

```mermaid
sequenceDiagram
 participant R as Rust 工作流
 participant A as 仿真节点
 participant F as 版本存储
 participant B as 离线节点
 R->>A: 采集专家轨迹
 A->>F: 数据与签名
 R->>B: 绑定冻结数据集
 B->>F: 读取轨迹
 B->>B: ACT 训练 不启动仿真
 B->>F: 写检查点
 R->>A: 重载策略并评测
 A-->>R: 测试结果
```

## A16 三类通信

```mermaid
flowchart LR
 V["Vue"] -->|控制 · HTTP| R["Rust"]
 R -->|控制 · JSONL| P["Python"]
 P -->|事件 · worker_seq| R
 R -->|事件 · SSE seq| V
 P <-->|数据 · 本地张量| G["CPU / GPU"]
 P -->|数据 · 文件| F[("产物目录")]
 R -->|授权读取| F
 V -->|媒体请求| R
```

## A17 Windows 本机

```mermaid
flowchart TB
 subgraph Win["Windows 11"]
 B["浏览器"] --> R["Rust 控制服务"]
 R --> DB[("本地 SQLite")]
 R --> J["Job Object"]
 J --> P["uv · Python 3.12"]
 P --> X["SAPIEN / PyTorch"]
 P --> F[("本地文件")]
 end
 X --> H["Vulkan / GPU"]
```

## A18 Docker 部署

```mermaid
flowchart TB
 V["浏览器"] --> C["Docker · Vue 静态文件与 Rust API"]
 C --> DB[("SQLite 本地持久卷")]
 C <-->|受限 HTTP 桥接| A["Windows 主机 Rust Agent"]
 A <-->|本地 JSONL| P["原生 Python 与驱动"]
 P --> F[("主机产物目录")]
 A -->|按 ID 传输| C
```

## A19 多 Worker 编排

```mermaid
flowchart LR
 subgraph Compose["V3 Compose"]
 R["Rust API / Scheduler"] --> DB[("关系库")]
 R --> O[("产物服务")]
 end
 R <-->|节点协议| A["Worker A · GPU 0"]
 R <-->|节点协议| B["Worker B · GPU 1"]
 R -.可选适配.-> K["V4 Kubernetes Job"]
 A & B --> O
 K --> O
```

## A20 真机安全边界

```mermaid
flowchart TB
 P["V4 推理进程"] -->|动作建议| G{"设备服务校验"}
 A["操作员授权与占用租约"] --> G
 G -->|许可且限位内| D["本地设备控制器"]
 G -->|拒绝或超时| S["设备侧安全停机"]
 E["独立急停"] --> S
 W["设备侧看门狗"] --> S
 S --> D
 D -->|只读遥测| T["审计与评测"]
```
