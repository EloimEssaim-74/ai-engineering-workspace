# RoboEval ｜ 产品与技术定向 v0.3

架构基线 02。XLeRobot 与单次跨语言监督已验证，以下描述各版本目标。以[任务书](../proposal/assignment/)和[提交版开题方案](../proposal/proposal-v2.5.1/body.tex)为依据。面向机器人实验人员，让用户在一个工作台配置、训练、比较和复查策略。长期覆盖多类模型的完整训练周期，包括从头训练、续训、微调和评测。每种能力按已验证组合开放。

## 版本边界

| 版本 | 交付与验收 |
|---|---|
| V1 核心闭环 | 本机单用户，Web 提交 Reach，XLeRobot + ManiSkill + PPO 完成训练、保存、重载、评测。展示真实日志、曲线与录像。 |
| V2 三月毕业版 | 兼容已有训练框架。Reach、Push 均能重置、控制、判定成败，完成 Push 训练测试。至少两组策略在同一任务各跑 ≥20 回合。交付四项指标、历史、CSV、回放、源码、依赖、部署和测试记录。另验收下表 V2 平台能力。 |
| V3 多训练范式 | S4 必验。仿真生成专家轨迹，离线训练 ACT 等模仿学习模型，重载后回到仿真评测。训练阶段无需启动仿真。S2 换机器人、S3 换引擎按工时安排，不阻塞 S4。 |
| V4 综合开发平台 | 管理多种训练框架，支持实验级环境隔离和复杂工作流。尝试 S6 真机推理与评测，实际执行前单独验证设备控制权、限位、急停和失联保护。通用深度学习保留扩展空间。 |

## 八项已确认的产品边界

| 决策 | V2 交付边界 | V3、V4 演进 |
|---|---|---|
| Q1 框架 | 标准插件和外部 Python 项目均可接入。后者配置解释器、入口、参数、日志与权重路径 | V4 评估自动识别框架及格式 |
| Q2 协作 | 实验室局域网登录、项目权限、资源共享与排队。轻量编辑，不支持多人同时编辑同一文件 | 保留开放平台扩展能力 |
| Q3 预览 | 优先传输仿真端渲染的视频流，保留录像回放 | V3 增加 Three.js 状态同步渲染，V4 评估人工干预 |
| Q4 数据 | 预留数据集接口 | S4 首用仿真专家轨迹，再扩展公开数据及用户采集数据 |
| Q5 兼容验证 | 冻结毕业功能 | V3 优先 S4，S2、S3 可延期 |
| Q6 模型 | 支持独立模型插件和算法自带模型两种形式 | 按训练框架声明可替换范围 |
| Q7 并发 | 全平台一个训练或评测执行槽，多用户提交后排队 | V3 用户指定设备并发，V4 评估自动资源分配 |
| Q8 恢复 | 失败留档，用户决定后续操作，不自动重跑 | V3 对明确可恢复错误有限重试，V4 仅在框架可靠支持时增加检查点恢复 |

**协作权限已选 A**。管理员登记并审核可执行项目及版本。普通成员仅能为获批版本配置允许的参数、提交运行。修改后的代码须重新审核。详见[软件设计](RoboEval-software-design.md)。

## 领域关系与职责

Project 组织 Experiment。一次 Experiment 包含多个 Run。每个 Run 固定一份配置快照，记录代码版本、解释器、种子和资源引用，产出 Artifact。检查点属于产物，可作为新 Run 的输入。按运行类型选择任务、算法、模型、环境、具身设备、数据集、计算资源与评测协议。机器人型号提供默认执行器和感知组合，允许替换兼容组件。

```mermaid
erDiagram
    PROJECT ||--o{ EXPERIMENT : groups
    EXPERIMENT ||--o{ RUN : contains
    RUN ||--|| CONFIG_SNAPSHOT : freezes
    RUN ||--o{ ARTIFACT : produces
    RUN ||--o{ RUN_INPUT : consumes
    ARTIFACT ||--o{ RUN_INPUT : supplies
    RUN ||--o{ RUN_EVENT : records
```

Web 请求经路由、输入校验、应用服务和领域规则处理。仓储负责持久化，注册中心声明能力，Runtime Gateway 隔离进程通信。控制平面管理意图、资源及事件。高频观测、动作与张量留在执行端，预览独立传输。

## 运行监督方案（本机进程已验证，持久化待实现）

Watcher 收集心跳、进程身份与退出码。Supervisor 对照期望与实际状态，持久化状态变化和事件。网页只读取服务端状态。主状态、执行阶段、健康度分开记录。

- 排队可取消。执行中请求停止进入 STOPPING，确认退出才标为 STOPPED 并释放资源。
- 心跳超时标记 UNREACHABLE，核验执行器身份与进程。未确认退出前保持执行槽占用，不重复启动。
- 正常退出且必要产物登记完成才算成功。V2 失败后人工重跑生成新 Run，关联来源，保留原记录。
- V2 验收用两个用户连续提交、刷新页面、主动停止、心跳丢失、服务重启和训练异常验证状态及排队顺序。

## 技术选型

| 位置 | V2 基线 | 约束 |
|---|---|---|
| 人机层 | Vue 3、TypeScript、Pinia、ECharts、现有 Three.js | 按应用服务与数据源隔离工作台。保留布局，示意场景显式标记，真实回放使用仿真录制视频。 |
| 交互层 | Rust、Axum、HTTP、SSE、内置单槽调度 | 单机模块化应用，单训练或评测槽。SSE 推送，HTTP 补读，刷新后按 ID 恢复。请求不等待训练。 |
| 接口层 | Python 类型协议、独立执行子进程、PyTorch、ManiSkill 现有 PPO、Gymnasium 环境接口 | 先用状态观测。逐步控制和张量运算在子进程内完成，不经过 Web。 |
| 持久化 | SQLite 与本地文件系统 | SQLite 管配置、状态、事件索引和产物清单。按运行 ID 隔离日志、权重、逐回合结果与视频。 |
| 验证 | Cargo、Python 集成测试、本机端到端测试 | 使用固定轨迹核算指标，记录运行命令、解释器、版本、设备、耗时、CPU/GPU 占用与异常。 |

## V2–V4 架构

[迁移报告](design/architecture/00-technology-migration.md) · [完整图集](design/architecture/atlas.pdf)

### V2 单槽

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

### V3 多 Worker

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

### V4 工作流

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

## 用户流程图

```mermaid
flowchart TD
  A["选择任务、机器人、观测、算法和设备"] --> B{"配置和资源兼容？"}
  B -->|否，显示原因| A
  B -->|是| C{"已有可用模型？"}
  C -->|从头训练| D["冻结配置，创建训练运行"]
  D --> E["监控曲线，保存检查点"]
  E --> X{"成功产出模型？"}
  X -->|失败或停止| Y["保存现场与日志，释放资源"]
  Y --> A
  X -->|是| F["选择同任务的两组策略"]
  C -->|直接评测| F
  F --> G["校验模型，锁定相同初始状态与评测协议"]
  G --> H["每组至少 20 回合，记录逐回合指标"]
  H --> I["对比结果，导出 CSV，回放视频"]
```

## 时序图

```mermaid
sequenceDiagram
  actor U as 用户
  participant V as 工作台
  participant A as Rust API
  participant B as SQLite
  participant D as Rust 调度模块
  participant W as Python SDK
  participant F as 文件目录
  U->>V: 提交实验配置
  V->>A: POST /api/v1/runs
  A->>B: 校验后写入配置和排队记录
  A-->>V: 202 与运行 ID
  D->>B: 原子领取作业
  D->>W: 启动训练或评测
  loop 运行中
    W-->>D: 带序号的进度事件
    D->>B: 更新状态与指标索引
    V->>A: 按 ID 订阅 SSE，缺口按游标查询
    A->>B: 读取新增记录
    A-->>V: 已提交事件与指标摘要
  end
  alt 用户停止
    V->>A: POST /api/v1/runs/{id}/stop
    A->>B: 写入停止请求
    D->>B: 读取停止请求
    D->>W: 通知退出，等待确认
  else 正常完成
    W->>F: 写入产物与清单
    W-->>D: 返回清单位置
  else 异常退出
    W-->>D: 退出码与错误摘要
  end
  D->>B: 确认退出，登记最终状态和可用产物
  V->>A: 查询结果
  A-->>V: 最终状态和产物链接
  Note over V,W: 评测是引用模型 ID 的新作业，复用同一流程
```

## 接口与数据约定

- GET /api/v1/capabilities 返回本机验证过的组合及不可用原因。校验任务、机器人、观测形状与单位、动作范围、控制周期、算法和设备。模型加载时再次核对环境签名。
- POST /api/v1/runs 接收 train 或 evaluate、配置版本、适配器 ID、随机种子和参数。评测额外传模型 ID 列表与测试协议 ID。只接受已注册实现，不执行页面传来的任意命令。
- GET /api/v1/runs/{id} 查看状态，GET /api/v1/runs/{id}/events?after=42 拉取增量。运行 ID 由路径确定，Event 包含 seq、kind 和 payload。GET /api/v1/runs/{id}/events/stream 使用同一 Event。大文件按产物 ID 获取。
- POST /api/v1/runs/{id}/stop 可重复提交。排队时直接取消，运行时进入 stopping，确认退出后才释放设备。重启发现失联作业时先核实进程，标记中断，禁止盲目重跑。
- 执行器提供 describe、validate、start、stop 与事件输出。计算设备负责探测和分配，环境负责 reset 与 step，机器人负责控制映射，传感器负责带时间戳和坐标系的观测。训练器声明所需数据，离线训练无需创建仿真环境。

## V1 至 V2 验收顺序

1. 本机验证 ManiSkill 基准任务、XLeRobot 资产、关节方向、重置、接触与视频录制。记录实际可用环境后再锁依赖版本。内置机械臂只用于定位环境问题。
2. Reach 贯通短训练、停止、重载、完整评测与页面回放。验证不兼容模型被拒绝、子进程异常可查、页面刷新不重复启动。
3. 使用同一组测试初始状态、控制周期、最大步数与终止规则比较两组检查点，保存真实逐回合记录。成功率取成功回合占比，累计奖励取回合奖励之和再跨回合平均，末步误差取末端或物体到目标的欧氏距离，动作变化量取相邻归一化动作差的 L2 范数均值，越小越平滑。单步回合无动作差，标为空并报告有效样本数。
4. 接入 Push，先用预设动作证明接触能推动物体，再验证 PPO。报告短跑与正式评测的区别，禁止把工作台示例值写入实验记录。

## 技术依据

[架构索引与 ADR](design/architecture/README.md) · [M02.9 实测](RoboEval/docs/m029.md) · [PPO 基线](https://github.com/mani-skill/ManiSkill/blob/main/examples/baselines/ppo/README.md)
